"""Operaciones docentes: asignaciones (RF22), consulta (RF15) y listado esperado (RF16).

No muta SCT ni cupos: esa responsabilidad es del módulo de cambios.
"""
import csv
import io

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from SCT.models import (
    AsignacionDocente, CambioTransitorio, Comision, Inscripcion,
    MembresiaDocente, PerfilUsuario, Turno, TurnoComision, Unidad,
)
from SCT.services.academico import alcance, perfil
from SCT.services.usuarios import bloquear_catedras, exigir_admin, registrar


def exigir_personal(actor):
    if perfil(actor).rol not in (PerfilUsuario.Rol.DOCENTE, PerfilUsuario.Rol.ADMIN):
        raise PermissionDenied


# ---------------------------------------------------------------- RF22
def asignar_docente(actor, docente_id, comision_id, unidad_id, modalidad, turno_id=None):
    """Compatibilidad para registrar una asignación individual."""
    return asignar_docentes(
        actor, docente_id, [comision_id], [unidad_id], modalidad,
        turno_id=turno_id,
    )[0]


@transaction.atomic
def asignar_docentes(actor, docente_id, comision_ids, unidad_ids, modalidad, turno_id=None):
    """Asigna en bloque todas las combinaciones comisión/unidad. Solo admin."""
    exigir_admin(actor)
    bloquear_catedras()

    def ids_unicos(valores):
        if isinstance(valores, (str, int)):
            valores = [valores]
        return list(dict.fromkeys(valores or []))

    comision_ids = ids_unicos(comision_ids)
    unidad_ids = ids_unicos(unidad_ids)
    if not comision_ids or not unidad_ids:
        raise ValidationError("Seleccioná al menos una comisión y una unidad.")
    try:
        docente = PerfilUsuario.objects.select_related("usuario").get(
            pk=docente_id, rol=PerfilUsuario.Rol.DOCENTE, desactivado_en__isnull=True,
        )
        comisiones = list(Comision.objects.select_related("cursada__catedra").filter(pk__in=comision_ids))
        unidades = list(Unidad.objects.select_related("cursada__catedra").filter(pk__in=unidad_ids))
    except (PerfilUsuario.DoesNotExist, ValueError, TypeError):
        raise ValidationError("Docente, comisión o unidad inexistente.")
    if len(comisiones) != len(comision_ids) or len(unidades) != len(unidad_ids):
        raise ValidationError("Docente, comisión o unidad inexistente.")
    if any(c.cursada.desactivada_en is not None for c in comisiones) or any(
        u.cursada.desactivada_en is not None for u in unidades
    ):
        raise ValidationError("No se pueden asignar docentes a una cursada desactivada.")
    turno = None
    if turno_id:
        try:
            turno = Turno.objects.get(pk=turno_id)
        except (Turno.DoesNotExist, ValueError, TypeError):
            raise ValidationError("El turno no existe.", code="turno")
    if modalidad not in AsignacionDocente.Modalidad.values:
        raise ValidationError("Modalidad inválida.")
    if modalidad == AsignacionDocente.Modalidad.ROTATIVA and turno is None:
        raise ValidationError("Una asignación rotativa requiere indicar el turno.", code="turno")
    if modalidad == AsignacionDocente.Modalidad.ROTATIVA and len(unidades) != 1:
        raise ValidationError("Una asignación rotativa corresponde a una sola unidad.")
    if modalidad == AsignacionDocente.Modalidad.FIJA and turno is not None:
        raise ValidationError("Una asignación fija abarca toda la unidad: no lleva turno.", code="turno")
    catedras = {comision.cursada.catedra_id for comision in comisiones}
    catedras.update(unidad.cursada.catedra_id for unidad in unidades)
    if len(catedras) != 1:
        raise ValidationError("Las comisiones y unidades deben pertenecer a una misma cátedra.", code="unidad")
    catedra_id = next(iter(catedras))
    catedra = comisiones[0].cursada.catedra
    if catedra.pk != catedra_id or not MembresiaDocente.objects.filter(
        docente=docente, catedra_id=catedra_id,
    ).exists():
        raise ValidationError(
            f"{docente.usuario.last_name}, {docente.usuario.first_name} no pertenece a la materia "
            f"«{catedra.nombre}». Agregala primero en Usuarios → Editar → Cátedras del docente.",
            code="catedra",
        )
    if turno:
        unidad = unidades[0]
        if turno.actividad.unidad_id != unidad.pk:
            raise ValidationError("El turno debe corresponder a la unidad seleccionada.", code="turno")
        ids_comisiones_turno = set(turno.comisiones.values_list("pk", flat=True))
        if any(comision.pk not in ids_comisiones_turno for comision in comisiones):
            raise ValidationError("Las comisiones deben estar habilitadas para el turno elegido.", code="turno")

    asignaciones = []
    for unidad in unidades:
        for comision in comisiones:
            if AsignacionDocente.objects.filter(
                docente=docente, comision=comision, unidad=unidad, turno=turno,
            ).exists():
                raise ValidationError("Una o más asignaciones ya existen.")
            asignacion = AsignacionDocente(
                docente=docente, comision=comision, unidad=unidad, turno=turno,
                modalidad=modalidad,
            )
            asignacion.full_clean()
            asignacion.save()
            registrar(actor, asignacion, "RF22", None, {
                "docente": docente.pk, "comision": comision.pk, "unidad": unidad.pk,
                "turno": turno.pk if turno else None, "modalidad": modalidad,
            }, catedra=catedra)
            asignaciones.append(asignacion)
    return asignaciones


CAMPOS_DE_FILA = ("catedra", "comision", "unidad", "turno")


class ErrorAsignacionFilas(ValidationError):
    """Errores de una carga por filas; ``errores`` indica fila, campo y mensaje de cada uno."""

    def __init__(self, errores):
        super().__init__([e["mensaje"] for e in errores])
        self.errores = errores


def _campo_del_error(exc):
    """Campo de la fila al que se atribuye un error de validación (o None)."""
    if hasattr(exc, "error_dict"):
        clave = next(iter(exc.error_dict), None)
        return clave if clave in CAMPOS_DE_FILA else None
    codigo = getattr(exc, "code", None)
    return codigo if codigo in CAMPOS_DE_FILA else None


@transaction.atomic
def asignar_docente_por_filas(actor, docente_id, filas):
    """Registra asignaciones por fila (comisiones, unidades, modalidad y turno opcional).

    Cada fila genera todas las combinaciones entre sus comisiones y unidades.
    Todo o nada: se revisan todas las filas y, si alguna falla, no se guarda ninguna.
    Los errores se devuelven por fila y campo (``ErrorAsignacionFilas``) en el orden de carga.
    """
    exigir_admin(actor)
    if not filas:
        raise ValidationError("Agregá al menos una fila de asignación.")
    creadas, errores = [], []
    for posicion, fila in enumerate(filas):
        try:
            with transaction.atomic():
                creadas.extend(asignar_docentes(
                    actor, docente_id, fila["comision_ids"], fila["unidad_ids"],
                    fila["modalidad"], turno_id=fila.get("turno_id"),
                ))
        except ValidationError as exc:
            errores.append({
                "fila": fila.get("indice", posicion),
                "campo": _campo_del_error(exc),
                "mensaje": " ".join(exc.messages),
            })
    if errores:
        raise ErrorAsignacionFilas(errores)
    return creadas


# ---------------------------------------------------------------- RF15
def turnos_del_docente(actor):
    """Turnos de las cátedras asignadas al docente o todas para administración."""
    exigir_personal(actor)
    return alcance(actor, Turno)


def turno_autorizado(actor, turno_id):
    """Devuelve el turno o levanta Turno.DoesNotExist (la vista responde 404, sin IDOR)."""
    return turnos_del_docente(actor).select_related(
        "actividad__tipo", "actividad__unidad__cursada__catedra",
    ).get(pk=turno_id)


def esperados(turno):
    """Misma lógica que cupos(): regulares - salidas + entradas, sin duplicar alumnos."""
    regulares = {
        i.pk: i for i in Inscripcion.objects.filter(
            comision__turnocomision__turno=turno,
            comision__turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
            fecha_baja__isnull=True,
        ).select_related("alumno__usuario")
    }
    cambios = CambioTransitorio.objects.filter(
        Q(estado__in=["activo", "efectivo"]) | Q(reubicacion_pendiente=True),
    )
    salen = set(cambios.filter(turno_origen=turno).values_list("inscripcion_id", flat=True))
    entran = {
        c.inscripcion_id: c.inscripcion for c in cambios.filter(
            turno_destino=turno, reubicacion_pendiente=False,
        ).select_related("inscripcion__alumno__usuario")
    }
    propios = [i for pk, i in regulares.items() if pk not in salen]
    externos = [i for pk, i in entran.items() if pk not in regulares]
    clave = lambda i: (i.alumno.usuario.last_name.lower(), i.alumno.usuario.first_name.lower())
    return sorted(propios, key=clave), sorted(externos, key=clave)


def detalle_turno(actor, turno_id):
    turno = turno_autorizado(actor, turno_id)
    propios, externos = esperados(turno)
    return {"turno": turno, "regulares": len(propios), "externos": len(externos),
            "total": len(propios) + len(externos)}


# ---------------------------------------------------------------- RF16
def _celda(valor):
    """Neutraliza inyección de fórmulas en planillas."""
    valor = str(valor)
    return "'" + valor if valor[:1] in ("=", "+", "-", "@", "\t", "\r") else valor


def exportar_csv(actor, turno_id):
    turno = turno_autorizado(actor, turno_id)
    propios, externos = esperados(turno)
    salida = io.StringIO(newline="")
    # Excel en configuración regional es-AR separa columnas con ";" y no con ",".
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(["Nombre", "Apellido", "Legajo", "Condición"])
    for condicion, filas in (("Regular", propios), ("Externo", externos)):
        for i in filas:
            u = i.alumno.usuario
            escritor.writerow([_celda(u.first_name), _celda(u.last_name),
                               _celda(i.alumno.legajo or ""), condicion])
    return salida.getvalue()
