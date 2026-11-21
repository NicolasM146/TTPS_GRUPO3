from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY
from django.contrib.auth.backends import BaseBackend
from django.db.models import Exists, OuterRef

from SCT.models import Inscripcion, PerfilUsuario
from SCT.services.academico import CODIGO_CATEDRA_DEMO, CODIGOS_CATEDRAS_DEMO, COMISIONES_DEMO

BACKEND_DEMO = "SCT.acceso_demo.AccesoDemoBackend"
DNI_DEMO = {"90000001": "1", "90000002": "2"}


def habilitado():
    return settings.DEBUG and settings.SCT_ACCESO_DEMO


def acceso_local(request):
    return habilitado() and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}


def sesion_demo(request):
    return request.session.get(BACKEND_SESSION_KEY) == BACKEND_DEMO and request.user.is_authenticated


def perfil_demo(comision):
    nombre, legajo = COMISIONES_DEMO[comision]
    inscripciones_reales = Inscripcion.objects.filter(
        alumno_id=OuterRef("pk"), fecha_baja__isnull=True,
    ).exclude(cursada__catedra__codigo__in=CODIGOS_CATEDRAS_DEMO)
    return PerfilUsuario.objects.select_related("usuario").filter(
        ~Exists(inscripciones_reales),
        usuario__username=nombre,
        usuario__is_staff=False,
        usuario__is_superuser=False,
        legajo=legajo,
        correo=f"{nombre}@example.com",
        rol=PerfilUsuario.Rol.ALUMNO,
        inscripcion__cursada__catedra__codigo=CODIGO_CATEDRA_DEMO,
        inscripcion__comision__numero=int(comision),
        inscripcion__fecha_baja__isnull=True,
    ).first()


def usuario_demo(dni):
    comision = DNI_DEMO.get(dni)
    if comision is None:
        return None

    perfil = perfil_demo(comision)
    if perfil and perfil.dni == dni and perfil.usuario.is_active and not perfil.usuario.has_usable_password():
        return perfil.usuario
    return None


class AccesoDemoBackend(BaseBackend):
    def authenticate(self, request, dni=None):
        if request is not None and acceso_local(request):
            return usuario_demo(dni)
        return None

    def get_user(self, user_id):
        if not habilitado():
            return None
        dni = PerfilUsuario.objects.filter(usuario_id=user_id).values_list("dni", flat=True).first()
        usuario = usuario_demo(dni)
        if usuario and usuario.pk == user_id:
            return usuario
        return None
