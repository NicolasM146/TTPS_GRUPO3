"""Motor de cambios transitorios del estudiante: solicitar (RF12), cancelar el propio
(RF13) y consultar activos e historial (RF14).

Los cupos no se guardan: ``cupos()`` los calcula desde los estados. Por eso solicitar y
cancelar solo cambian estados, siempre con los turnos bloqueados en orden de pk y
revalidando dentro de la transacción.

Los rechazos de una solicitud se registran en ``IntentoFallidoSCT`` *fuera* de la
transacción que se revierte, para que el rollback no los borre (alimentan RF25).
"""
from datetime import datetime, time, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from SCT.models import (
    CambioTransitorio, IntentoFallidoSCT, Inscripcion, PerfilUsuario, Turno, TurnoComision,
)
from SCT.models.academico import EstadoCronograma
from SCT.services.academico import (
    _unidades_visibles, apertura_unidad, cupos, minutos_anticipacion_sct, perfil,
)
from SCT.services.usuarios import registrar

Estado = CambioTransitorio.Estado
Motivo = IntentoFallidoSCT.Motivo


class SolicitudRechazada(ValidationError):
    """Rechazo de negocio de una solicitud. Lleva el turno y el motivo para registrarlo."""

    def __init__(self, mensaje, motivo, turno):
        super().__init__(mensaje)
        self.motivo = motivo
        self.turno = turno


# ---------------------------------------------------------------- utilidades compartidas
def alumno_de(user):
    p = perfil(user)
    if p.rol != PerfilUsuario.Rol.ALUMNO:
        raise PermissionDenied
    return p


def bloquear_turnos(ids):
    # Orden estable por pk para evitar interbloqueos entre operaciones concurrentes.
    list(Turno.objects.select_for_update().filter(pk__in=set(ids)).order_by("pk"))


def turno_origen(inscripcion, actividad):
    """Turno habitual de la comisión del estudiante para esa actividad."""
    turnos = list(Turno.objects.filter(
        actividad=actividad, es_recuperacion=False,
        turnocomision__comision=inscripcion.comision,
        turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
    ).distinct())
    if len(turnos) != 1:
        raise ValidationError("No se pudo determinar el turno habitual del estudiante para esa actividad.")
    return turnos[0]


def origen_operativo(origen):
    """¿El turno de origen y su actividad siguen habilitados (la clase se dicta)?"""
    return (origen.estado == EstadoCronograma.HABILITADO
            and origen.actividad.estado == EstadoCronograma.HABILITADO)


def origen_con_lugar(origen):
    """¿Puede el estudiante volver a su turno de origen? Se evalúa con su SCT todavía activo."""
    if not origen_operativo(origen):
        return False
    plazas, _ = cupos(origen)
    return plazas >= 1


def ventana_solicitud(catedra, unidad, turno):
    """(apertura, cierre) de la ventana de solicitud, o None si la política no está configurada.

    La solicitud se permite hasta el inicio del turno (o el cierre de la unidad si es
    anterior). Los minutos de anticipación solo limitan la cancelación de un SCT.
    """
    apertura = apertura_unidad(catedra, unidad)
    if apertura is None or catedra.limite_sct_por_defecto is None:
        return None
    cierre = turno.inicio
    if unidad.cierre_sct:
        cierre = min(cierre, unidad.cierre_sct)
    return apertura, cierre


# ---------------------------------------------------------------- RF12
def solicitar_sct(user, turno_destino_id):
    """Solicita un cambio transitorio hacia ``turno_destino_id`` para el estudiante.

    Levanta ``Turno.DoesNotExist`` si el turno no existe o el estudiante no puede verlo
    (otra cátedra, unidad no liberada o recuperación no autorizada), y
    ``SolicitudRechazada`` ante un rechazo de negocio, que queda registrado.
    """
    alumno = alumno_de(user)
    try:
        with transaction.atomic():
            return _solicitar(user, alumno, turno_destino_id)
    except SolicitudRechazada as error:
        IntentoFallidoSCT.objects.create(
            alumno=alumno, actividad=error.turno.actividad, turno_destino=error.turno,
            catedra=error.turno.actividad.unidad.cursada.catedra, motivo=error.motivo,
        )
        raise


def _solicitar(user, alumno, turno_id):
    ahora = timezone.now()
    turno = Turno.objects.select_related(
        "actividad__unidad__cursada__catedra",
    ).get(pk=turno_id)
    actividad = turno.actividad
    unidad = actividad.unidad
    cursada = unidad.cursada
    catedra = cursada.catedra
    inscripcion = Inscripcion.objects.select_related("comision").filter(
        alumno=alumno, cursada=cursada, fecha_baja__isnull=True,
    ).first()
    # Lo que el estudiante no puede ver no existe para él (se filtra en el backend).
    if inscripcion is None or cursada.desactivada_en is not None:
        raise Turno.DoesNotExist
    visibles = {u.pk for u in _unidades_visibles([cursada.pk], ahora)}
    if unidad.pk not in visibles:
        raise Turno.DoesNotExist
    if turno.es_recuperacion and not TurnoComision.objects.filter(
        turno=turno, comision=inscripcion.comision,
        tipo_vinculo=TurnoComision.Vinculo.HABILITADA,
    ).exists():
        raise Turno.DoesNotExist

    def rechazar(mensaje, motivo):
        raise SolicitudRechazada(mensaje, motivo, turno)

    try:
        origen = turno_origen(inscripcion, actividad)
    except ValidationError as error:
        rechazar(" ".join(error.messages), Motivo.OTRO)

    bloquear_turnos([origen.pk, turno.pk])
    turno.refresh_from_db()
    actividad.refresh_from_db()
    if (turno.estado != EstadoCronograma.HABILITADO
            or actividad.estado != EstadoCronograma.HABILITADO):
        rechazar("El turno está suspendido o cancelado.", Motivo.TURNO_SUSPENDIDO)
    if origen.pk == turno.pk:
        rechazar("Ese es tu turno habitual.", Motivo.TURNO_NO_HABILITADO)
    ventana = ventana_solicitud(catedra, unidad, turno)
    if ventana is None:
        rechazar("La cátedra todavía no configuró la política de cambios transitorios.",
                 Motivo.FUERA_DE_VENTANA)
    apertura, cierre = ventana
    if not (apertura <= ahora < cierre):
        rechazar("La solicitud está fuera del plazo permitido para este turno.",
                 Motivo.FUERA_DE_VENTANA)
    if CambioTransitorio.objects.select_for_update().filter(
        inscripcion=inscripcion, actividad=actividad, estado=Estado.ACTIVO,
    ).exists():
        rechazar("Ya tenés un cambio activo para esta actividad.", Motivo.SCT_ACTIVO)
    _, disponibles = cupos(turno)
    if disponibles < 1:
        rechazar("No hay cupos disponibles en ese turno.", Motivo.SIN_CUPO)

    cambio = CambioTransitorio(
        inscripcion=inscripcion, actividad=actividad, turno_origen=origen, turno_destino=turno,
    )
    cambio.full_clean()
    cambio.save()
    registrar(
        user, cambio, "RF12", None,
        {"inscripcion": inscripcion.pk, "turno_origen": origen.pk, "turno_destino": turno.pk},
        catedra=catedra,
    )
    return cambio


# ---------------------------------------------------------------- RF13
@transaction.atomic
def cancelar_sct_propio(user, sct_id):
    """Cancela un SCT propio activo si queda lugar en el turno de origen (RF13).

    Levanta ``CambioTransitorio.DoesNotExist`` si el SCT no existe o es de otra persona.
    """
    alumno = alumno_de(user)
    cambio = CambioTransitorio.objects.get(pk=sct_id, inscripcion__alumno=alumno)
    bloquear_turnos([cambio.turno_origen_id, cambio.turno_destino_id])
    cambio = CambioTransitorio.objects.select_for_update().select_related(
        "turno_origen__actividad", "turno_destino",
        "actividad__unidad__cursada__catedra",
    ).get(pk=cambio.pk)
    ahora = timezone.now()
    if cambio.estado != Estado.ACTIVO:
        raise ValidationError("Solo se pueden cancelar cambios activos.")
    catedra = cambio.actividad.unidad.cursada.catedra
    unidad = cambio.actividad.unidad
    limite = cambio.turno_destino.inicio - timedelta(
        minutes=minutos_anticipacion_sct(catedra, unidad) or 0,
    )
    if ahora >= limite:
        raise ValidationError("Ya no se puede cancelar: pasó el plazo mínimo de anticipación.")
    origen = cambio.turno_origen
    if not origen_operativo(origen):
        raise ValidationError(
            "No podés cancelar el cambio: tu turno original está suspendido o cancelado."
        )
    if not origen_con_lugar(origen):
        raise ValidationError(
            "No podés cancelar el cambio: no hay vacantes disponibles en tu turno original."
        )
    cambio.estado = Estado.CANCELADO_ALUMNO
    cambio.fecha_cancelacion = ahora
    cambio.cancelado_por = user
    cambio.reubicacion_pendiente = False
    cambio.save()
    registrar(user, cambio, "RF13", {"estado": Estado.ACTIVO}, {"estado": cambio.estado},
              catedra=catedra)
    return cambio


# ---------------------------------------------------------------- RF14
def estado_visible(cambio, ahora=None):
    """Estado que ve el estudiante, derivado de las fechas.

    Activo: vigente y su turno de destino todavía no terminó. Efectivo: vigente (nunca
    cancelado) y su turno de destino ya terminó. No se guarda: nadie tiene que actualizarlo.
    """
    ahora = ahora or timezone.now()
    if cambio.estado == Estado.ACTIVO:
        if cambio.turno_destino.fin > ahora:
            return "activo", "Activo"
        return "efectivo", "Efectivo"
    if cambio.estado == Estado.EFECTIVO:
        return "efectivo", "Efectivo"
    if cambio.estado == Estado.CANCELADO_ALUMNO:
        return "cancelado_alumno", "Cancelado por el estudiante"
    return "cancelado_admin", "Cancelado administrativamente"


def puede_cancelar(cambio, ahora=None):
    """Indicación para la pantalla; la cancelación se vuelve a validar en el servidor."""
    ahora = ahora or timezone.now()
    if cambio.estado != Estado.ACTIVO:
        return False
    catedra = cambio.actividad.unidad.cursada.catedra
    unidad = cambio.actividad.unidad
    return ahora < cambio.turno_destino.inicio - timedelta(
        minutes=minutos_anticipacion_sct(catedra, unidad) or 0,
    )


def mis_cambios(user, desde=None, hasta=None):
    """(activos, historial) del estudiante. El filtro de fechas es por fecha de solicitud."""
    alumno = alumno_de(user)
    ahora = timezone.now()
    base = CambioTransitorio.objects.filter(inscripcion__alumno=alumno).select_related(
        "inscripcion__comision", "actividad__tipo", "actividad__unidad__cursada__catedra",
        "turno_origen", "turno_destino",
    ).prefetch_related("turno_destino__turnocomision_set__comision")
    vigente = Q(estado=Estado.ACTIVO, turno_destino__fin__gt=ahora)
    activos = base.filter(vigente).order_by("turno_destino__inicio", "pk")
    historial = base.exclude(vigente).order_by("-fecha_solicitud", "-pk")
    if desde:
        historial = historial.filter(fecha_solicitud__date__gte=desde)
    if hasta:
        historial = historial.filter(fecha_solicitud__date__lte=hasta)
    return activos, historial


def cambio_propio(user, pk):
    """Levanta CambioTransitorio.DoesNotExist si no existe o es de otra persona."""
    return CambioTransitorio.objects.select_related(
        "inscripcion__alumno__usuario", "inscripcion__comision", "actividad__tipo",
        "actividad__unidad__cursada__catedra", "turno_origen", "turno_destino",
    ).prefetch_related("turno_destino__turnocomision_set__comision").get(
        pk=pk, inscripcion__alumno=alumno_de(user),
    )
