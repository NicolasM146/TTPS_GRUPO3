"""Portal del estudiante: solicitar (RF12), cancelar (RF13) y consultar cambios (RF14).

Las reglas viven en SCT.services.cambios; acá solo se traducen a pantallas.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from SCT.forms.cambios import FiltroHistorialForm
from SCT.models import CambioTransitorio, PerfilUsuario, Turno
from SCT.services import cambios as motor
from SCT.services.academico import perfil


def solo_alumno(vista):
    @wraps(vista)
    @login_required
    @never_cache
    def ejecutar(request, *args, **kwargs):
        if perfil(request.user).rol != PerfilUsuario.Rol.ALUMNO:
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return ejecutar


def _hora(valor):
    return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M")


def _numeros(turno):
    return sorted(v.comision.numero for v in turno.turnocomision_set.all())


def _cambio_o_404(user, pk):
    try:
        return motor.cambio_propio(user, pk)
    except CambioTransitorio.DoesNotExist:
        raise Http404


# ---------------------------------------------------------------- RF12
@solo_alumno
@require_POST
def solicitar(request):
    destino = reverse("SCT:cronograma")
    cursada = request.POST.get("cursada", "")
    if cursada.isdigit():
        destino += f"?cursada={cursada}"
    try:
        turno_id = int(request.POST.get("turno", ""))
    except ValueError:
        raise Http404
    try:
        cambio = motor.solicitar_sct(request.user, turno_id)
    except Turno.DoesNotExist:
        raise Http404
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect(destino)
    messages.success(request, "Tu cambio transitorio quedó registrado. Guardá el comprobante.")
    return redirect("SCT:comprobante_cambio", pk=cambio.pk)


@solo_alumno
@require_safe
def comprobante(request, pk):
    cambio = _cambio_o_404(request.user, pk)
    return render(request, "cambios/comprobante.html", {
        "cambio": cambio, "alumno": cambio.inscripcion.alumno,
        "comisiones_destino": _numeros(cambio.turno_destino),
        "estado": motor.estado_visible(cambio)[1],
    })


# ---------------------------------------------------------------- RF14
@solo_alumno
@require_safe
def mis_cambios(request):
    formulario = FiltroHistorialForm(request.GET or None)
    desde = hasta = None
    if formulario.is_valid():
        desde, hasta = formulario.cleaned_data["desde"], formulario.cleaned_data["hasta"]
    activos, historial = motor.mis_cambios(request.user, desde, hasta)
    ahora = timezone.now()
    activos = list(activos)
    for cambio in activos:
        cambio.numeros_destino = _numeros(cambio.turno_destino)
        cambio.cancelable = motor.puede_cancelar(cambio, ahora)
    pagina = Paginator(historial, 10).get_page(request.GET.get("pagina"))
    for cambio in pagina:
        cambio.numeros_destino = _numeros(cambio.turno_destino)
        cambio.estado_clave, cambio.estado_final = motor.estado_visible(cambio, ahora)
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "cambios/mis_cambios.html", {
        "activos": activos, "pagina": pagina, "formulario": formulario,
        "consulta": consulta.urlencode(),
    })


# ---------------------------------------------------------------- RF13
@solo_alumno
@require_http_methods(["GET", "POST"])
def cancelar(request, pk):
    cambio = _cambio_o_404(request.user, pk)
    if request.method == "POST":
        try:
            motor.cancelar_sct_propio(request.user, pk)
        except CambioTransitorio.DoesNotExist:
            raise Http404
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, "Cambio cancelado. Volvés a tu turno habitual.")
        return redirect("SCT:mis_cambios")
    return render(request, "cambios/confirmar_cancelacion.html", {
        "cambio": cambio, "comisiones_destino": _numeros(cambio.turno_destino),
        "hora_destino": _hora(cambio.turno_destino.inicio),
    })