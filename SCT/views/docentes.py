"""Pantallas del módulo docente: turnos (RF15), listado CSV (RF16) y asignaciones (RF22).

Las reglas de negocio y los permisos viven en SCT.services.docentes.
"""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from SCT.forms.docentes import AsignacionForm, FiltroTurnosForm
from SCT.models import AsignacionDocente, Turno
from SCT.services import docentes as doc
from SCT.views.usuarios import restringida


def _turno_o_404(user, pk):
    # Un turno fuera del alcance del usuario es indistinguible de uno inexistente.
    try:
        return doc.turno_autorizado(user, pk)
    except Turno.DoesNotExist:
        raise Http404


def _numeros_comisiones(turno):
    return sorted(
        v.comision.numero for v in turno.turnocomision_set.all()
    )


@restringida()
@require_safe
def turnos(request):
    form = FiltroTurnosForm(request.GET or None)
    desde, hasta = timezone.localdate(), None
    if form.is_valid():
        desde = form.cleaned_data["desde"] or desde
        hasta = form.cleaned_data["hasta"]
    qs = doc.turnos_del_docente(request.user).select_related(
        "actividad__tipo", "actividad__unidad__cursada__catedra",
    ).prefetch_related("turnocomision_set__comision").filter(inicio__date__gte=desde)
    if hasta:
        qs = qs.filter(inicio__date__lte=hasta)
    pagina = Paginator(qs.order_by("inicio", "pk"), 12).get_page(request.GET.get("pagina"))
    for turno in pagina:
        turno.numeros = _numeros_comisiones(turno)
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "docentes/turnos.html", {
        "formulario": form, "pagina": pagina, "consulta": consulta.urlencode(), "desde": desde,
    })


@restringida()
@require_safe
def turno_detalle(request, pk):
    turno = _turno_o_404(request.user, pk)
    regulares, externos = doc.esperados(turno)
    return render(request, "docentes/turno_detalle.html", {
        "turno": turno, "numeros": _numeros_comisiones(turno),
        "regulares": regulares, "externos": externos,
        "total": len(regulares) + len(externos),
    })


@restringida()
@require_safe
def exportar(request, pk):
    turno = _turno_o_404(request.user, pk)
    contenido = doc.exportar_csv(request.user, turno.pk)
    respuesta = HttpResponse(contenido.encode("utf-8-sig"), content_type="text/csv; charset=utf-8")
    nombre = f"turno-{turno.pk}-{timezone.localtime(turno.inicio):%Y%m%d}.csv"
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@restringida(admin=True)
@require_http_methods(["GET", "POST"])
def asignaciones(request):
    form = AsignacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            doc.asignar_docente(
                request.user, d["docente"].pk, d["comision"].pk, d["unidad"].pk,
                d["modalidad"], d["turno"].pk if d["turno"] else None,
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Asignación registrada.")
            return redirect("SCT:asignaciones")
    lista = AsignacionDocente.objects.select_related(
        "docente__usuario", "comision__cursada__catedra", "unidad", "turno__actividad",
    ).order_by("-pk")
    pagina = Paginator(lista, 12).get_page(request.GET.get("pagina"))
    return render(request, "docentes/asignaciones.html", {"formulario": form, "pagina": pagina})