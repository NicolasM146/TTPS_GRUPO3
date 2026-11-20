from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from SCT.acceso_demo import acceso_local, sesion_demo
from SCT.forms.academico import etiqueta, formulario
from SCT.models import PerfilUsuario
from SCT.services.academico import (
    MODELOS, TITULOS, alcance, cronograma_alumno, cronograma_demo,
    eliminar_actividad, es_admin, exigir_gestion, guardar, inscripciones_alumno,
    inscripciones_demo, perfil,
)


def menu(user):
    if perfil(user).rol == PerfilUsuario.Rol.ALUMNO:
        return []
    claves = list(MODELOS) if es_admin(user) else ["catedras", "unidades", "actividades", "turnos"]
    return [(k, TITULOS[k]) for k in claves]


@require_safe
def listado(request, recurso):
    if recurso not in MODELOS:
        raise Http404
    exigir_gestion(request.user, recurso)
    objetos = alcance(request.user, MODELOS[recurso]).order_by("pk")
    filas = []
    for obj in objetos:
        detalle = ""
        if recurso == "turnos":
            detalle = f"{obj.inicio:%d/%m/%Y %H:%M} · {obj.aula} · Capacidad: {obj.capacidad} · {obj.get_estado_display()}"
            detalle += " · Recuperación" if obj.es_recuperacion else " · Regular"
        elif recurso == "catedras":
            detalle = f"Anticipación: {obj.anticipacion_minutos} min · Apertura: {obj.dias_apertura} días · Límite SCT: {obj.limite_sct_por_defecto}"
        elif recurso == "actividades":
            detalle = obj.get_estado_display()
        filas.append((obj, etiqueta(obj), detalle))
    return render(request, "SCT/academico/listado.html", {
        "filas": filas, "recurso": recurso, "titulo": TITULOS[recurso],
        "menu": menu(request.user),
        "puede_crear": es_admin(request.user) or recurso != "catedras",
    })


@require_http_methods(["GET", "POST"])
def editar(request, recurso, pk=None):
    if recurso not in MODELOS:
        raise Http404
    exigir_gestion(request.user, recurso)
    if recurso == "catedras" and pk is None and not es_admin(request.user):
        raise PermissionDenied
    obj = get_object_or_404(alcance(request.user, MODELOS[recurso]), pk=pk) if pk else None
    form = formulario(recurso)(request.POST or None, instance=obj, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            guardar(request.user, recurso, form)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        except IntegrityError:
            form.add_error(None, "Los datos cambiaron o ya existe un registro equivalente. Revisá el formulario.")
        else:
            messages.success(request, "Los cambios se guardaron correctamente.")
            return redirect("SCT:listado", recurso=recurso)
    return render(request, "SCT/academico/formulario.html", {
        "form": form, "titulo": ("Editar " if pk else "Crear ") + TITULOS[recurso],
        "recurso": recurso, "menu": menu(request.user),
    })


@require_http_methods(["GET", "POST"])
def baja(request, pk):
    exigir_gestion(request.user, "actividades")
    obj = get_object_or_404(alcance(request.user, MODELOS["actividades"]), pk=pk)
    if request.method == "POST":
        try:
            eliminar_actividad(request.user, obj.pk)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, "Actividad dada de baja; se conservó su historial.")
        return redirect("SCT:listado", recurso="actividades")
    return render(request, "SCT/academico/baja.html", {"obj": etiqueta(obj), "menu": menu(request.user)})


@require_safe
@never_cache
def cronograma(request):
    demo = not request.user.is_authenticated
    mostrar_cierre_demo = False
    if request.user.is_authenticated:
        alumno = perfil(request.user)
        if alumno.rol != PerfilUsuario.Rol.ALUMNO:
            return redirect("SCT:listado", recurso="turnos")
        mostrar_cierre_demo = sesion_demo(request)
        inscripciones = inscripciones_alumno(request.user)
    elif acceso_local(request):
        return redirect("SCT:ingresar_demo")
    elif settings.DEBUG:
        inscripciones = inscripciones_demo()
    else:
        raise PermissionDenied

    materias = {
        str(inscripcion.cursada_id): inscripcion.cursada
        for inscripcion in inscripciones.select_related("cursada__catedra").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "cursada_id",
        )
    }
    cursada_pedida = request.GET.get("cursada")
    if cursada_pedida and cursada_pedida not in materias:
        raise Http404
    materia = materias.get(cursada_pedida) or next(iter(materias.values()), None)
    if materia is None:
        filas = []
    elif demo:
        filas = cronograma_demo(materia.pk)
    else:
        filas = cronograma_alumno(request.user, materia.pk)

    numeros_destino = sorted({
        numero for fila in filas if not fila["habitual"] and not fila["turno"].es_recuperacion
        for numero in fila["comisiones"]
    })
    destinos = {str(numero): numero for numero in numeros_destino}
    destino = destinos.get(request.GET.get("destino"))

    actividades = {}
    for fila in filas:
        actividad = fila["turno"].actividad
        if actividad.pk not in actividades:
            actividades[actividad.pk] = {
                "actividad": actividad, "comision": fila["comision_habitual"],
                "habituales": [], "alternativos": [], "recuperaciones": [],
            }
        grupo = actividades[actividad.pk]
        if fila["habitual"]:
            grupo["habituales"].append(fila)
        elif fila["turno"].es_recuperacion:
            grupo["recuperaciones"].append(fila)
        elif destino is None or destino in fila["comisiones"]:
            grupo["alternativos"].append(fila)

    return render(request, "SCT/academico/cronograma.html", {
        "actividades": actividades.values(), "demo": demo,
        "mostrar_cierre_demo": mostrar_cierre_demo,
        "numeros_destino": numeros_destino, "destino": destino,
        "materias": materias.values(), "materia": materia,
    })
