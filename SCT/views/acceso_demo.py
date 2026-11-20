from django import forms
from django.contrib.auth import authenticate, login, logout
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from SCT.acceso_demo import DNI_DEMO, acceso_local, sesion_demo


class FormularioDniDemo(forms.Form):
    dni = forms.RegexField(
        label="DNI",
        regex=r"\A[0-9]{8}\Z",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "username", "maxlength": 8}),
        error_messages={"invalid": "Ingresá 8 números."},
    )


@never_cache
@require_http_methods(["GET", "POST"])
def ingresar(request):
    if not acceso_local(request):
        raise Http404
    if request.user.is_authenticated:
        return redirect("SCT:cronograma")

    formulario = FormularioDniDemo(request.POST if request.method == "POST" else None)
    if request.method == "POST" and formulario.is_valid():
        usuario = authenticate(request, dni=formulario.cleaned_data["dni"])
        if usuario is not None:
            login(request, usuario)
            return redirect("SCT:cronograma")
        formulario.add_error("dni", "Ingresá uno de los DNI de prueba disponibles.")

    return render(request, "SCT/academico/acceso_demo.html", {
        "formulario": formulario, "dnis_demo": DNI_DEMO,
    })


@never_cache
@require_POST
def salir(request):
    if not acceso_local(request) or not sesion_demo(request):
        raise Http404
    logout(request)
    return redirect("SCT:ingresar_demo")
