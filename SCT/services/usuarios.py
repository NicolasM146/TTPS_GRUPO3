"""Administración de cuentas, pertenencia e inscripciones con auditoría."""
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from SCT.models import (
    CambioTransitorio, Catedra, Comision, EventoAuditoria, Inscripcion,
    MembresiaDocente, PerfilUsuario, TokenConfirmacion, Turno,
)
from SCT.services.academico import catedras_visibles, perfil


def exigir_admin(actor):
    if perfil(actor).rol != PerfilUsuario.Rol.ADMIN:
        raise PermissionDenied


def exigir_gestion_cuenta(actor, datos, cuenta_id):
    rol_actor = perfil(actor).rol
    if rol_actor == PerfilUsuario.Rol.ADMIN:
        return
    if (
        rol_actor == PerfilUsuario.Rol.DOCENTE
        and cuenta_id is None
        and datos.get("rol") == PerfilUsuario.Rol.ALUMNO
    ):
        return
    raise PermissionDenied


def registrar(actor, obj, operacion, antes=None, despues=None, motivo="", catedra=None):
    EventoAuditoria.objects.create(
        actor=actor, rol_actor=perfil(actor).rol if actor else "Sistema",
        entidad=obj._meta.model_name, entidad_id=obj.pk, operacion=operacion,
        antes=antes, despues=despues, justificacion=motivo, catedra=catedra,
    )


def datos_publicables(p):
    return {"nombre": p.usuario.first_name, "apellido": p.usuario.last_name,
            "correo": p.correo, "legajo": p.legajo, "dni": p.dni,
            "rol": p.rol, "activo": p.usuario.is_active,
            "eliminado": bool(p.eliminado_en)}


def bloquear_catedras():
    # Mismo coordinador que el módulo académico, siempre en orden estable.
    list(Catedra.objects.select_for_update().order_by("pk"))


def crear_perfil(*, nombre, apellido, correo, rol, legajo=None, dni=""):
    u = get_user_model()(username="sct_" + uuid4().hex, first_name=nombre,
                         last_name=apellido, email=correo.lower(), is_active=False)
    u.set_unusable_password()
    u.full_clean()
    u.save()
    p = PerfilUsuario(usuario=u, correo=correo.lower(), rol=rol, legajo=legajo or None, dni=dni)
    p.full_clean()
    p.save()
    return p


def inscribir(p, comision, *, permitir_reasignacion=False):
    if p.rol != PerfilUsuario.Rol.ALUMNO:
        raise ValidationError("La inscripción requiere un estudiante.")
    actual = Inscripcion.objects.filter(alumno=p, cursada=comision.cursada, fecha_baja__isnull=True).first()
    if actual:
        if actual.comision_id != comision.pk:
            raise ValidationError("El estudiante ya tiene otra comisión en esta cátedra. Requiere revisión.")
        return actual
    if (
        Inscripcion.objects.filter(alumno=p, cursada=comision.cursada).exists()
        and not permitir_reasignacion
    ):
        raise ValidationError("Existe una baja previa en esta cátedra. Requiere revisión administrativa.")
    if comision.cursada.desactivada_en is not None:
        raise ValidationError("No se puede inscribir alumnos en una cursada desactivada.")
    i = Inscripcion(alumno=p, cursada=comision.cursada, comision=comision)
    i.full_clean()
    i.save()
    return i


@transaction.atomic
def guardar_cuenta(actor, datos, cuenta_id=None):
    exigir_gestion_cuenta(actor, datos, cuenta_id)
    bloquear_catedras()
    list(PerfilUsuario.objects.select_for_update().filter(rol=PerfilUsuario.Rol.ADMIN).order_by("pk"))
    nueva = cuenta_id is None
    comisiones = list(datos.get("comisiones", []))
    catedras = list(datos.get("catedras", []))
    rol = datos["rol"]
    if perfil(actor).rol == PerfilUsuario.Rol.DOCENTE:
        visibles = set(catedras_visibles(actor).values_list("pk", flat=True))
        if any(comision.cursada.catedra_id not in visibles for comision in comisiones):
            raise PermissionDenied
    if rol == PerfilUsuario.Rol.ALUMNO and (
        not datos.get("legajo") or (nueva and not comisiones)
    ):
        raise ValidationError("El estudiante requiere legajo y, al crearlo, al menos una comisión.")
    if rol == PerfilUsuario.Rol.DOCENTE and not catedras:
        raise ValidationError("El docente requiere al menos una cátedra.")
    cursadas = [c.cursada_id for c in comisiones]
    if len(cursadas) != len(set(cursadas)):
        raise ValidationError("Seleccioná una sola comisión por cátedra.")
    if nueva:
        p = crear_perfil(**{k: datos.get(k, "") for k in ("nombre", "apellido", "correo", "rol", "legajo", "dni")})
        antes = None
        inscripciones_a_dar_de_baja = []
    else:
        p = PerfilUsuario.objects.select_for_update().select_related("usuario").get(pk=cuenta_id)
        if p.eliminado_en:
            raise ValidationError("Una cuenta eliminada lógicamente no se puede editar.")
        antes = datos_publicables(p)
        if p.rol != rol:
            raise ValidationError("Para conservar el historial, esta pantalla no permite cambiar el rol de una cuenta existente.")
        inscripciones_a_dar_de_baja = []
        if rol == PerfilUsuario.Rol.ALUMNO:
            seleccionadas = {comision.pk for comision in comisiones}
            inscripciones_actuales = Inscripcion.objects.select_for_update().filter(
                alumno=p, fecha_baja__isnull=True,
            ).order_by("pk")
            inscripciones_a_dar_de_baja = [
                inscripcion for inscripcion in inscripciones_actuales
                if inscripcion.comision_id not in seleccionadas
            ]
            if inscripciones_a_dar_de_baja and not datos.get("motivo_baja", "").strip():
                raise ValidationError("Indicá el motivo para registrar la baja de inscripción.")
        if p.email_confirmado_en and p.correo.lower() != datos["correo"].lower():
            raise ValidationError("El correo de una cuenta activada requiere un proceso de revisión de identidad.")
        p.usuario.first_name = datos["nombre"]
        p.usuario.last_name = datos["apellido"]
        p.usuario.email = datos["correo"].lower()
        p.correo = datos["correo"].lower()
        p.legajo = datos.get("legajo") or None
        if "dni" in datos:
            p.dni = datos["dni"]
        p.full_clean()
        # El username de alumnos puede ser su legajo (p. ej. "10001/1"); no se
        # modifica en esta pantalla y su formato no coincide con el validador Django.
        p.usuario.full_clean(exclude=["username"])
        p.usuario.save()
        p.save()
    if rol == PerfilUsuario.Rol.ALUMNO:
        cursadas_reasignadas = {inscripcion.cursada_id for inscripcion in inscripciones_a_dar_de_baja}
        for inscripcion in inscripciones_a_dar_de_baja:
            _baja_inscripcion(actor, inscripcion, datos["motivo_baja"].strip())
        for comision in comisiones:
            inscribir(
                p,
                comision,
                permitir_reasignacion=comision.cursada_id in cursadas_reasignadas,
            )
    if rol == PerfilUsuario.Rol.DOCENTE:
        MembresiaDocente.objects.filter(docente=p).exclude(catedra__in=catedras).delete()
        for c in catedras:
            m, _ = MembresiaDocente.objects.get_or_create(docente=p, catedra=c)
            m.full_clean()
    registrar(actor, p, "RF08.2" if nueva else "RF08.3", antes, datos_publicables(p))
    return p


def _baja_inscripcion(actor, i, motivo):
    if i.fecha_baja:
        return
    ahora = timezone.now()
    relacionados = CambioTransitorio.objects.filter(inscripcion=i, estado="activo")
    ids = set(relacionados.values_list("turno_origen_id", flat=True)) | set(relacionados.values_list("turno_destino_id", flat=True))
    list(Turno.objects.filter(pk__in=ids).select_for_update().order_by("pk"))
    for cambio in CambioTransitorio.objects.select_for_update().filter(
        inscripcion=i, estado="activo",
    ).filter(Q(turno_origen__inicio__gt=ahora) | Q(turno_destino__inicio__gt=ahora)).order_by("pk"):
        cambio.estado = CambioTransitorio.Estado.CANCELADO_ADMIN
        cambio.fecha_cancelacion = ahora
        cambio.cancelado_por = actor
        cambio.motivo_cancelacion = motivo
        cambio.reubicacion_pendiente = False
        cambio.save()
        registrar(actor, cambio, "RF21_cancelacion_sct", {"estado": "activo"},
                  {"estado": cambio.estado}, motivo, i.cursada.catedra)
    i.fecha_baja = ahora
    i.save(update_fields=["fecha_baja"])
    registrar(actor, i, "RF21", {"vigente": True}, {"vigente": False}, motivo, i.cursada.catedra)


@transaction.atomic
def baja_inscripcion(actor, inscripcion_id, motivo):
    exigir_admin(actor)
    if not motivo.strip():
        raise ValidationError("Indicá el motivo de la baja.")
    bloquear_catedras()
    i = Inscripcion.objects.select_for_update().select_related("cursada__catedra").get(pk=inscripcion_id)
    _baja_inscripcion(actor, i, motivo)


@transaction.atomic
def _cambiar_estado_cuenta(actor, cuenta_id, motivo, *, eliminar=False):
    exigir_admin(actor)
    if not motivo.strip():
        raise ValidationError("Indicá el motivo de la eliminación lógica." if eliminar else "Indicá el motivo de la desactivación.")
    bloquear_catedras()
    list(PerfilUsuario.objects.select_for_update().filter(rol="administrador").order_by("pk"))
    p = PerfilUsuario.objects.select_for_update().select_related("usuario").get(pk=cuenta_id)
    if actor.pk == p.usuario_id:
        raise ValidationError("No podés desactivar tu propia cuenta.")
    if p.desactivado_en or p.eliminado_en:
        return
    if p.rol == "administrador" and not PerfilUsuario.objects.filter(
        rol="administrador", usuario__is_active=True,
    ).exclude(pk=p.pk).exists():
        raise ValidationError("No se puede desactivar al último administrador activo.")
    antes = datos_publicables(p)
    for i in Inscripcion.objects.select_for_update().filter(alumno=p, fecha_baja__isnull=True).order_by("pk"):
        _baja_inscripcion(actor, i, motivo)
    ahora = timezone.now()
    p.desactivado_en = ahora
    if eliminar:
        p.eliminado_en = ahora
    p.save(update_fields=["desactivado_en", "eliminado_en"] if eliminar else ["desactivado_en"])
    p.usuario.is_active = False
    p.usuario.save(update_fields=["is_active"])
    from django.contrib.sessions.models import Session
    from django.contrib.auth import SESSION_KEY
    for sesion in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        if str(sesion.get_decoded().get(SESSION_KEY)) == str(p.usuario_id):
            sesion.delete()
    TokenConfirmacion.objects.filter(perfil=p, usado_en__isnull=True, invalidado_en__isnull=True).update(invalidado_en=timezone.now())
    registrar(actor, p, "RF08.4_eliminacion_logica" if eliminar else "RF08.4", antes, datos_publicables(p), motivo)


def desactivar_cuenta(actor, cuenta_id, motivo):
    return _cambiar_estado_cuenta(actor, cuenta_id, motivo)


def eliminar_cuenta_logica(actor, cuenta_id, motivo):
    """Inhabilita la cuenta y conserva todos sus datos e historial."""
    return _cambiar_estado_cuenta(actor, cuenta_id, motivo, eliminar=True)


@transaction.atomic
def reactivar_cuenta(actor, cuenta_id):
    exigir_admin(actor)
    p = PerfilUsuario.objects.select_for_update().select_related("usuario").get(pk=cuenta_id)
    if p.eliminado_en:
        raise ValidationError("Una cuenta eliminada lógicamente no se puede reactivar.")
    if not p.desactivado_en:
        raise ValidationError("La cuenta no está desactivada.")
    antes = datos_publicables(p)
    p.desactivado_en = None
    p.save(update_fields=["desactivado_en"])
    # Una cuenta pendiente de confirmar debe seguir inactiva hasta completar
    # su activación por correo.
    p.usuario.is_active = bool(p.email_confirmado_en)
    p.usuario.save(update_fields=["is_active"])
    registrar(actor, p, "RF08.4_reactivacion", antes, datos_publicables(p))
