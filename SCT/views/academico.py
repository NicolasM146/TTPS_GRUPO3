from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from SCT.acceso_demo import acceso_local, sesion_demo
from SCT.forms.academico import formulario
from SCT.models import Catedra, Inscripcion, PerfilUsuario
from SCT.services.academico import (
    catedras_visibles, cronograma_inscripciones, eliminar_catedra, es_admin,
    exigir_gestion, guardar_catedra, inscripciones_alumno, inscripciones_demo, perfil,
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


@login_required
@never_cache
@require_safe
def materias(request):
    exigir_gestion(request.user, "catedras")
    buscar = (request.GET.get("buscar") or "").strip()
    qs = catedras_visibles(request.user).annotate(
        alumnos_activos=Count(
            "cursada__inscripcion",
            filter=Q(cursada__inscripcion__fecha_baja__isnull=True),
            distinct=True,
        ),
    ).order_by("nombre")
    if buscar:
        qs = qs.filter(Q(nombre__icontains=buscar) | Q(codigo__icontains=buscar))
    query = request.GET.copy()
    query.pop("pagina", None)
    pagina = Paginator(qs, 12).get_page(request.GET.get("pagina"))
    return render(request, "academico/materias.html", {
        "pagina": pagina,
        "buscar": buscar,
        "query": query.urlencode(),
        "es_admin": es_admin(request.user),
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def materia_form(request, pk=None):
    exigir_gestion(request.user, "catedras")
    if pk is None:
        if not es_admin(request.user):
            raise PermissionDenied("Solo administración puede crear materias.")
        catedra = None
        titulo = "Crear materia"
    else:
        catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
        titulo = f"Editar materia · {catedra.nombre}"
    form_cls = formulario("catedras")
    form = form_cls(request.POST or None, instance=catedra, user=request.user)
    if request.method == "POST" and form.is_valid():
        guardar_catedra(request.user, form)
        messages.success(
            request,
            "Materia creada correctamente." if pk is None else "Materia actualizada correctamente.",
        )
        return redirect("SCT:materias")
    return render(request, "academico/materia_form.html", {
        "titulo": titulo,
        "formulario": form,
        "editando": pk is not None,
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def eliminar_materia(request, pk):
    if not es_admin(request.user):
        raise PermissionDenied("Solo administración puede eliminar materias.")
    catedra = get_object_or_404(Catedra, pk=pk)
    alumnos_activos = Inscripcion.objects.filter(
        cursada__catedra=catedra, fecha_baja__isnull=True,
    ).count()
    error = None
    if request.method == "POST":
        try:
            eliminar_catedra(request.user, catedra)
            messages.success(request, f"Materia «{catedra.nombre}» eliminada.")
            return redirect("SCT:materias")
        except ValidationError as exc:
            error = exc.messages[0]
    return render(request, "academico/materia_eliminar.html", {
        "catedra": catedra,
        "alumnos_activos": alumnos_activos,
        "error": error,
    })
