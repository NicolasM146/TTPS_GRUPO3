"""Identificación, enlaces de un uso y límites persistentes sin guardar secretos."""
import hashlib
import logging
import secrets
import smtplib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.password_validation import validate_password
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from SCT.models import Inscripcion, LimiteIntentos, PerfilUsuario, TokenConfirmacion
from SCT.services.usuarios import registrar


logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """El proveedor no pudo aceptar o entregar un correo del sistema."""


class AccesoSCTBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        p = identificar(username or "")
        u = p.usuario if p else None
        if u is None:
            get_user_model()().set_password(password)
            return None
        if u.check_password(password) and self.user_can_authenticate(u) and p.email_confirmado_en:
            return u
        return None


def identificar(valor):
    valor = valor.strip()
    candidatos = PerfilUsuario.objects.select_related("usuario").filter(
        Q(rol="alumno", legajo=valor) | Q(correo__iexact=valor)
    )
    # Identificadores ambiguos se rechazan, nunca se elige arbitrariamente una cuenta.
    filas = list(candidatos[:2])
    return filas[0] if len(filas) == 1 else None


@transaction.atomic
def permitir_intento(ambito, valor):
    ahora = timezone.now()
    clave = hashlib.sha256((ambito + ":" + valor.strip().lower()).encode()).hexdigest()
    limite, _ = LimiteIntentos.objects.select_for_update().get_or_create(clave=clave, defaults={"inicio": ahora})
    ventana = settings.SCT_LIMITE_VENTANA_SEGUNDOS
    if limite.inicio + timedelta(seconds=ventana) <= ahora:
        limite.inicio, limite.cantidad = ahora, 0
    limite.cantidad += 1
    limite.save()
    return limite.cantidad <= settings.SCT_LIMITE_INTENTOS


def permitir_peticion(request, ambito, identificador):
    return permitir_intento(ambito + "_cuenta", identificador)


def _clave_limite_login(valor):
    return hashlib.sha256(("login_cuenta:" + valor.strip().lower()).encode()).hexdigest()


@transaction.atomic
def login_permitido(identificador):
    ahora = timezone.now()
    clave = _clave_limite_login(identificador)
    limite, _ = LimiteIntentos.objects.select_for_update().get_or_create(clave=clave, defaults={"inicio": ahora})
    if limite.inicio + timedelta(seconds=900) <= ahora:
        limite.inicio, limite.cantidad = ahora, 0
        limite.save(update_fields=["inicio", "cantidad"])
    return limite.cantidad < 5


@transaction.atomic
def registrar_fallo_login(identificador):
    ahora = timezone.now()
    clave = _clave_limite_login(identificador)
    limite, _ = LimiteIntentos.objects.select_for_update().get_or_create(clave=clave, defaults={"inicio": ahora})
    if limite.inicio + timedelta(seconds=900) <= ahora:
        limite.inicio, limite.cantidad = ahora, 0
    limite.cantidad += 1
    limite.save(update_fields=["inicio", "cantidad"])
    return limite.cantidad >= 5


@transaction.atomic
def reiniciar_intentos_login(identificador):
    clave = _clave_limite_login(identificador)
    LimiteIntentos.objects.filter(clave=clave).update(inicio=timezone.now(), cantidad=0)


def _enviar(correo, enlace):
    destinatario = correo
    remitente = settings.DEFAULT_FROM_EMAIL
    if settings.SCT_EMAIL_TEST_MODE:
        # Resend procesa este destinatario simulado sin enviar a una casilla real.
        destinatario = settings.SCT_EMAIL_TEST_RECIPIENT
        remitente = "onboarding@resend.dev"
    try:
        enviado = mail.send_mail(
            "Acceso al Sistema de Cambios Transitorios",
            "Para continuar con tu solicitud de acceso al SCT, abrí este enlace de un solo uso:\n\n" + enlace,
            remitente,
            [destinatario],
        )
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("Falló la entrega de un correo de acceso: %s", type(exc).__name__)
        raise EmailDeliveryError from exc
    if enviado != 1:
        logger.warning("El backend de correo no aceptó el mensaje de acceso")
        raise EmailDeliveryError


def emitir_token(p, finalidad, base_url, *, enviar=True):
    ahora = timezone.now()
    TokenConfirmacion.objects.filter(perfil=p, finalidad=finalidad, usado_en__isnull=True,
                                    invalidado_en__isnull=True).update(invalidado_en=ahora)
    secreto = secrets.token_urlsafe(32)
    segundos = settings.SCT_ACTIVACION_SEGUNDOS if finalidad == "activacion" else settings.SCT_RECUPERACION_SEGUNDOS
    TokenConfirmacion.objects.create(perfil=p, resumen=hashlib.sha256(secreto.encode()).hexdigest(),
                                    finalidad=finalidad, correo_destino=p.correo,
                                    vence_en=ahora + timedelta(seconds=segundos))
    enlace = (settings.SCT_URL_PUBLICA or base_url).rstrip("/") + reverse("SCT:confirmar_enlace", args=[secreto])
    if enviar:
        transaction.on_commit(lambda: _enviar(p.correo, enlace))
    return p.correo, enlace


def enviar_token(datos):
    """Envía un token ya persistido, fuera de la transacción que lo creó."""
    _enviar(*datos)


@transaction.atomic
def solicitar_registro(legajo, password, base_url, *, enviar=True):
    p = PerfilUsuario.objects.select_for_update().select_related("usuario").filter(rol="alumno", legajo=legajo).first()
    if not p or p.desactivado_en or p.usuario.is_active or p.email_confirmado_en:
        return
    if not Inscripcion.objects.filter(alumno=p, fecha_baja__isnull=True).exists():
        return
    validate_password(password, p.usuario)
    p.usuario.set_password(password)
    p.usuario.save(update_fields=["password"])
    registrar(None, p, "RF03_solicitud", despues={"activacion_pendiente": True})
    return emitir_token(p, "activacion", base_url, enviar=enviar)


@transaction.atomic
def invitar_cuenta(actor, p, base_url, *, enviar=True):
    from django.core.exceptions import PermissionDenied

    from SCT.services.academico import catedras_visibles, perfil

    rol_actor = perfil(actor).rol
    if rol_actor != PerfilUsuario.Rol.ADMIN:
        if rol_actor != PerfilUsuario.Rol.DOCENTE or p.rol != PerfilUsuario.Rol.ALUMNO:
            raise PermissionDenied
        visibles = catedras_visibles(actor)
        if not p.inscripcion_set.filter(
            fecha_baja__isnull=True,
            comision__cursada__catedra__in=visibles,
        ).exists():
            raise PermissionDenied
    p = PerfilUsuario.objects.select_for_update().select_related("usuario").get(pk=p.pk)
    if p.desactivado_en or p.usuario.is_active or p.email_confirmado_en:
        raise ValidationError("La cuenta ya fue activada.")
    if p.rol == "alumno" and not Inscripcion.objects.filter(alumno=p, fecha_baja__isnull=True).exists():
        raise ValidationError("El estudiante requiere una inscripción vigente.")
    return emitir_token(p, "activacion", base_url, enviar=enviar)


@transaction.atomic
def solicitar_recuperacion(identificador, base_url, *, enviar=True):
    p = identificar(identificador)
    if p is None:
        # RF07 admite también el correo del estudiante.
        p = PerfilUsuario.objects.select_related("usuario").filter(correo__iexact=identificador.strip()).first()
    if p is None:
        return
    p = PerfilUsuario.objects.select_for_update().select_related("usuario").get(pk=p.pk)
    if p.usuario.is_active and p.email_confirmado_en:
        return emitir_token(p, "recuperacion", base_url, enviar=enviar)


def buscar_token(secreto):
    return TokenConfirmacion.objects.select_related("perfil__usuario").filter(
        resumen=hashlib.sha256(secreto.encode()).hexdigest(), usado_en__isnull=True,
        invalidado_en__isnull=True, vence_en__gt=timezone.now(),
    ).first()


@transaction.atomic
def consumir_token(secreto, password=None):
    preliminar = buscar_token(secreto)
    if not preliminar:
        raise ValidationError("El enlace venció o ya fue utilizado. Solicitá uno nuevo.")
    p = PerfilUsuario.objects.select_for_update().select_related("usuario").get(pk=preliminar.perfil_id)
    t = TokenConfirmacion.objects.select_for_update().get(pk=preliminar.pk)
    ahora = timezone.now()
    if p.desactivado_en or t.usado_en or t.invalidado_en or t.vence_en <= ahora or t.correo_destino.lower() != p.correo.lower():
        raise ValidationError("El enlace venció o ya fue utilizado.")
    if t.finalidad == "recuperacion" and (not p.usuario.is_active or not p.email_confirmado_en):
        raise ValidationError("El enlace ya no está disponible.")
    if t.finalidad == "activacion":
        if p.email_confirmado_en or p.usuario.is_active:
            raise ValidationError("La cuenta ya fue activada.")
        if p.rol == "alumno" and not Inscripcion.objects.filter(alumno=p, fecha_baja__isnull=True).exists():
            raise ValidationError("No hay una inscripción vigente para activar esta cuenta.")
        p.email_confirmado_en = ahora
        p.usuario.is_active = True
    if password:
        validate_password(password, p.usuario)
        p.usuario.set_password(password)
    elif not p.usuario.has_usable_password() or t.finalidad == "recuperacion":
        raise ValidationError("Definí una contraseña para continuar.")
    p.usuario.save()
    p.save(update_fields=["email_confirmado_en"])
    t.usado_en = ahora
    t.save(update_fields=["usado_en"])
    TokenConfirmacion.objects.filter(perfil=p, usado_en__isnull=True, invalidado_en__isnull=True).update(invalidado_en=ahora)
    registrar(None, p, "RF03" if t.finalidad == "activacion" else "RF07", despues={"cuenta_activa": True})
    return p
