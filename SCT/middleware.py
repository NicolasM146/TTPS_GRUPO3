"""Respuesta uniforme ante accesos sin permiso."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from SCT.models import PerfilUsuario

MENSAJE_DEFECTO = "No tenés permisos para acceder a esa sección."


class AccesoDenegadoRedirige:
    """Devuelve al usuario a la pantalla anterior cuando una URL le está vedada.

    La autorización real sigue ocurriendo en servidor (vistas y servicios); este
    middleware solo cambia la respuesta de ``PermissionDenied`` para usuarios
    autenticados con perfil SCT. Para anónimos o cuentas sin perfil se mantiene 403.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, PermissionDenied):
            return None
        user = request.user
        if not user.is_authenticated or not user.is_active:
            return None
        try:
            rol = user.perfilusuario.rol
        except PerfilUsuario.DoesNotExist:
            return None
        texto = str(exception) or MENSAJE_DEFECTO
        messages.error(request, texto)
        anterior = request.META.get("HTTP_REFERER", "")
        if (
            anterior
            and url_has_allowed_host_and_scheme(anterior, {request.get_host()}, request.is_secure())
            and not anterior.split("?")[0].rstrip("/").endswith(request.path.rstrip("/"))
        ):
            return redirect(anterior)
        return redirect("SCT:cronograma" if rol == PerfilUsuario.Rol.ALUMNO else "SCT:padron")
