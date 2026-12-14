"""Adaptador CSV provisional: una identidad por legajo, inscripciones por cursada."""
import csv
import io
import re
import unicodedata

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q

from SCT.models import Comision, Cursada, Inscripcion, PerfilUsuario
from SCT.services.academico import catedras_visibles, perfil
from SCT.services.usuarios import bloquear_catedras, crear_perfil, datos_publicables, inscribir, registrar


# Solo letras (con tildes, ñ, ü) y espacios entre palabras: sin números ni símbolos.
SOLO_LETRAS = re.compile(r"[^\W\d_]+(?:[ '\-][^\W\d_]+)*")


def validar_nombre(valor, etiqueta):
    """Devuelve el nombre normalizado o levanta ValidationError si tiene algo que no sea letra."""
    texto = unicodedata.normalize("NFC", " ".join(valor.split()))
    if not SOLO_LETRAS.fullmatch(texto):
        raise ValidationError(f"{etiqueta} inválido: solo puede tener letras y espacios.")
    return texto


def exigir_padron(actor):
    if perfil(actor).rol not in ("docente", "administrador"):
        raise PermissionDenied


def consultar_padron(actor, filtros=None):
    exigir_padron(actor)
    qs = Inscripcion.objects.filter(cursada__catedra__in=catedras_visibles(actor)).select_related(
        "alumno__usuario", "comision", "cursada__catedra",
    ).order_by("alumno__usuario__last_name", "alumno__usuario__first_name", "pk")
    f = filtros or {}
    if f.get("catedras"):
        qs = qs.filter(cursada__catedra__in=f["catedras"])
    for palabra in f.get("buscar", "").split():
        qs = qs.filter(
            Q(alumno__usuario__first_name__icontains=palabra)
            | Q(alumno__usuario__last_name__icontains=palabra)
            | Q(alumno__legajo__icontains=palabra)
            | Q(alumno__correo__icontains=palabra)
            | Q(alumno__dni__icontains=palabra)
        )
    for campo, ruta in (("legajo", "alumno__legajo__icontains"), ("dni", "alumno__dni__icontains")):
        if f.get(campo):
            qs = qs.filter(**{ruta: f[campo]})
    for palabra in f.get("nombre", "").split():
        qs = qs.filter(Q(alumno__usuario__first_name__icontains=palabra) | Q(alumno__usuario__last_name__icontains=palabra))
    if f.get("desde"):
        qs = qs.filter(fecha_alta__date__gte=f["desde"])
    if f.get("hasta"):
        qs = qs.filter(fecha_alta__date__lte=f["hasta"])
    return qs


def leer_csv(archivo):
    contenido = archivo.read(settings.SCT_CSV_MAX_BYTES + 1)
    if len(contenido) > settings.SCT_CSV_MAX_BYTES:
        raise ValidationError("El archivo supera el tamaño permitido.")
    if not archivo.name.lower().endswith(".csv"):
        raise ValidationError("Seleccioná un archivo con extensión .csv.")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError("El archivo debe estar codificado en UTF-8.")
    if "\x00" in texto:
        raise ValidationError("El archivo contiene caracteres no válidos.")
    primera = texto.splitlines()[0] if texto.splitlines() else ""
    delimitador = ";" if primera.count(";") > primera.count(",") else ","
    lector = csv.DictReader(io.StringIO(texto, newline=""), delimiter=delimitador, strict=True)
    try:
        columnas = [(c or "").strip().lower() for c in (lector.fieldnames or [])]
    except csv.Error:
        raise ValidationError("El encabezado CSV tiene una estructura inválida.")
    columnas = ["correo" if c == "email" else c for c in columnas]
    requeridas = {"legajo", "apellido", "nombre", "correo", "comision"}
    if not requeridas.issubset(columnas) or len(columnas) != len(set(columnas)):
        raise ValidationError("Se requieren columnas únicas: legajo, apellido, nombre, correo/email y comision.")
    lector.fieldnames = columnas
    try:
        filas = list(lector)
    except csv.Error:
        raise ValidationError("El archivo CSV tiene una estructura inválida.")
    if len(filas) > settings.SCT_CSV_MAX_FILAS:
        raise ValidationError("El archivo supera la cantidad de filas permitida.")
    return filas


@transaction.atomic
def importar_padron(actor, cursada_id, archivo):
    exigir_padron(actor)
    bloquear_catedras()
    cursada = Cursada.objects.select_related("catedra").get(pk=cursada_id)
    if not catedras_visibles(actor).filter(pk=cursada.catedra_id).exists():
        raise PermissionDenied
    if cursada.desactivada_en is not None:
        raise ValidationError("No se puede importar padrón en una cursada desactivada.")
    filas = leer_csv(archivo)
    resultado = {
        "procesados": 0, "creados": 0, "actualizados": 0, "sin_cambios": 0,
        "comisiones_creadas": 0, "errores": [],
    }
    comisiones_antes = Comision.objects.filter(cursada=cursada).count()
    vistos = set()
    for numero, fila in enumerate(filas, start=2):
        try:
            with transaction.atomic():
                if None in fila or any(v is None for v in fila.values()):
                    raise ValidationError("La cantidad de columnas no coincide con el encabezado.")
                fila = {k: v.strip() for k, v in fila.items()}
                if not all(fila[k] for k in ("legajo", "apellido", "nombre", "correo", "comision")):
                    raise ValidationError("Faltan datos obligatorios.")
                fila["apellido"] = validar_nombre(fila["apellido"], "Apellido")
                fila["nombre"] = validar_nombre(fila["nombre"], "Nombre")
                if fila["legajo"] in vistos:
                    raise ValidationError("Legajo repetido dentro del archivo.")
                vistos.add(fila["legajo"])
                valor_comision = fila["comision"]
                if not re.fullmatch(r"[0-9]+", valor_comision):
                    raise ValidationError("La comisión debe ser un número entero positivo.")
                numero_comision = int(valor_comision)
                if numero_comision < 1 or numero_comision > 2147483647:
                    raise ValidationError("La comisión debe ser un número entero positivo.")
                comision, comision_creada = Comision.objects.get_or_create(
                    cursada=cursada, numero=numero_comision,
                )
                if comision_creada:
                    comision.full_clean()
                    registrar(
                        actor, comision, "alta_academica",
                        despues={"id": comision.pk, "cursada": cursada.pk, "numero": comision.numero},
                        catedra=cursada.catedra,
                    )
                p = PerfilUsuario.objects.select_for_update().select_related("usuario").filter(legajo=fila["legajo"]).first()
                nuevo = p is None
                antes = datos_publicables(p) if p else None
                if p and p.rol != "alumno":
                    raise ValidationError("El legajo está asociado a otro rol. Requiere revisión.")
                if p and p.email_confirmado_en and p.correo.lower() != fila["correo"].lower():
                    raise ValidationError("El correo difiere del confirmado. Requiere revisión.")
                if nuevo:
                    p = crear_perfil(nombre=fila["nombre"], apellido=fila["apellido"], correo=fila["correo"],
                                     legajo=fila["legajo"], dni=fila.get("dni", ""), rol="alumno")
                else:
                    p.usuario.first_name, p.usuario.last_name = fila["nombre"], fila["apellido"]
                    p.usuario.email = p.correo = fila["correo"].lower()
                    if fila.get("dni"):
                        p.dni = fila["dni"]
                    p.full_clean()
                    p.usuario.full_clean()
                    p.usuario.save()
                    p.save()
                existente = Inscripcion.objects.filter(alumno=p, cursada=cursada, fecha_baja__isnull=True).exists()
                inscribir(p, comision)
                despues = datos_publicables(p)
                cambio = antes != despues or not existente
                if nuevo or cambio:
                    registrar(actor, p, "RF01_fila", antes, despues, catedra=cursada.catedra)
                resultado["procesados"] += 1
                resultado["creados" if nuevo else "actualizados" if cambio else "sin_cambios"] += 1
        except (ValidationError, IntegrityError) as error:
            # Nunca se vuelcan valores privados ni mensajes SQL en la respuesta.
            mensaje = "Datos duplicados o incompatibles con otra cuenta." if isinstance(error, IntegrityError) else " ".join(error.messages)
            resultado["errores"].append({"fila": numero, "mensaje": mensaje})
    resultado["comisiones_creadas"] = (
        Comision.objects.filter(cursada=cursada).count() - comisiones_antes
    )
    registrar(actor, cursada, "RF01", despues={k: v for k, v in resultado.items() if k != "errores"} |
              {"errores": len(resultado["errores"])}, catedra=cursada.catedra)
    return resultado