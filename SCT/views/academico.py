from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from SCT.acceso_demo import acceso_local, sesion_demo
from SCT.models import PerfilUsuario
from SCT.services.academico import (
    cronograma_inscripciones, inscripciones_alumno, inscripciones_demo, perfil,
)


@require_safe
@never_cache
def cronograma(request):
    demo = not request.user.is_authenticated
    mostrar_cierre_demo = False
    if request.user.is_authenticated:
        alumno = perfil(request.user)
        if alumno.rol != PerfilUsuario.Rol.ALUMNO:
            raise PermissionDenied("El cronograma personal está disponible para estudiantes.")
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

    unidades, filas = cronograma_inscripciones(inscripciones, materia.pk) if materia else ([], [])

    destinos = {
        str(numero): numero
        for fila in filas if not fila["habitual"] and not fila["turno"].es_recuperacion
        for numero in fila["comisiones"]
    }
    destino = destinos.get(request.GET.get("destino"))

    actividades_por_unidad = {unidad.pk: {} for unidad in unidades}
    for fila in filas:
        actividad = fila["turno"].actividad
        actividades = actividades_por_unidad[actividad.unidad_id]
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

    return render(request, "cronograma/cronograma.html", {
        "bloques_unidades": [
            {"unidad": unidad, "actividades": actividades_por_unidad[unidad.pk].values()}
            for unidad in unidades
        ],
        "demo": demo,
        "mostrar_cierre_demo": mostrar_cierre_demo,
        "numeros_destino": sorted(destinos.values()), "destino": destino,
        "materias": materias.values(), "materia": materia,
    })
