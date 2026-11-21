from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from SCT.acceso_demo import acceso_local, sesion_demo
from SCT.models import PerfilUsuario
from SCT.services.academico import (
    cronograma_alumno, cronograma_demo, inscripciones_alumno, inscripciones_demo, perfil,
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

    return render(request, "cronograma/cronograma.html", {
        "actividades": actividades.values(), "demo": demo,
        "mostrar_cierre_demo": mostrar_cierre_demo,
        "numeros_destino": numeros_destino, "destino": destino,
        "materias": materias.values(), "materia": materia,
    })
