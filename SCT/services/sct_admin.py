"""Operaciones administrativas sobre cambios transitorios: RF10, RF19 y RF20.

Implementación provisoria del módulo 4 con las firmas acordadas para el módulo de
cambios. Los cupos se calculan desde los estados (ver ``cupos()``), así que acá no hay
ningún contador que mantener: cancelar un SCT es cambiar su estado y auditarlo.
Si el módulo 3 entrega sus servicios, se reemplaza el cuerpo de estas funciones y las
pantallas no cambian.
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from SCT.models import Actividad, CambioTransitorio, Inscripcion, Turno, TurnoComision
from SCT.models.academico import EstadoCronograma
from SCT.services.academico import alcance, catedra_de, catedras_visibles, cupos
from SCT.services.docentes import exigir_personal
from SCT.services.usuarios import registrar

Estado = CambioTransitorio.Estado
ESTADOS_SUSPENSION = (EstadoCronograma.SUSPENDIDO, EstadoCronograma.CANCELADO)


# ---------------------------------------------------------------- consultas con alcance
def cambios_en_alcance(actor):
    """Cambios de las cátedras sobre las que el usuario puede operar."""
    exigir_personal(actor)
    return CambioTransitorio.objects.select_related(
        "inscripcion__alumno__usuario", "inscripcion__comision",
        "actividad__unidad__cursada__catedra", "actividad__tipo",
        "turno_origen", "turno_destino",
    ).filter(actividad__unidad__cursada__catedra__in=catedras_visibles(actor).values("pk"))


def cambio_en_alcance(actor, pk):
    """Levanta CambioTransitorio.DoesNotExist si no existe o está fuera de alcance."""
    return cambios_en_alcance(actor).get(pk=pk)


def turno_en_alcance(actor, pk):
    exigir_personal(actor)
    return alcance(actor, Turno).select_related(
        "actividad__tipo", "actividad__unidad__cursada__catedra",
    ).get(pk=pk)


def actividad_en_alcance(actor, pk):
    exigir_personal(actor)
    return alcance(actor, Actividad).select_related(
        "tipo", "unidad__cursada__catedra",
    ).get(pk=pk)


def inscripcion_por_legajo(actor, legajo, turno_destino):
    """Inscripción vigente del legajo en la cátedra del turno (sin revelar otros datos)."""
    exigir_personal(actor)
    inscripcion = Inscripcion.objects.select_related(
        "alumno__usuario", "comision", "cursada__catedra",
    ).filter(
        alumno__legajo=(legajo or "").strip(), fecha_baja__isnull=True,
        cursada=turno_destino.actividad.unidad.cursada,
    ).first()
    if inscripcion is None:
        raise ValidationError("No hay un estudiante con ese legajo inscripto en la cátedra del turno.")
    return inscripcion


# ---------------------------------------------------------------- utilidades internas
def _texto_obligatorio(texto, mensaje):
    texto = (texto or "").strip()
    if not texto:
        raise ValidationError(mensaje)
    return texto


def _bloquear_turnos(ids):
    # Orden estable por pk para evitar interbloqueos entre operaciones concurrentes.
    list(Turno.objects.select_for_update().filter(pk__in=set(ids)).order_by("pk"))


def _origen_con_lugar(turno_origen):
    """¿Puede el estudiante volver a su turno de origen? Se evalúa antes de cancelar."""
    if (turno_origen.estado != EstadoCronograma.HABILITADO
            or turno_origen.actividad.estado != EstadoCronograma.HABILITADO):
        return False
    plazas, _ = cupos(turno_origen)
    return plazas >= 1


def _cancelar(actor, cambio, motivo, operacion, ahora):
    """Cancela un SCT activo. Los turnos y el SCT ya deben estar bloqueados."""
    hay_lugar = _origen_con_lugar(cambio.turno_origen)
    cambio.estado = Estado.CANCELADO_ADMIN
    cambio.fecha_cancelacion = ahora
    cambio.cancelado_por = actor
    cambio.motivo_cancelacion = motivo
    # Sin lugar en el origen no se inventa una plaza: queda pendiente de reubicación.
    cambio.reubicacion_pendiente = not hay_lugar
    cambio.save()
    registrar(
        actor, cambio, operacion, {"estado": Estado.ACTIVO},
        {"estado": cambio.estado, "reubicacion_pendiente": cambio.reubicacion_pendiente},
        motivo, cambio.actividad.unidad.cursada.catedra,
    )
    return cambio


# ---------------------------------------------------------------- RF19
@transaction.atomic
def cancelar_sct_administrativo(actor, sct_id, motivo):
    """Cancela un SCT activo. Docente o administrador dentro de su cátedra."""
    exigir_personal(actor)
    motivo = _texto_obligatorio(motivo, "Indicá el motivo de la cancelación.")
    cambio = cambio_en_alcance(actor, sct_id)
    _bloquear_turnos([cambio.turno_origen_id, cambio.turno_destino_id])
    cambio = CambioTransitorio.objects.select_for_update().get(pk=cambio.pk)
    ahora = timezone.now()
    if cambio.estado != Estado.ACTIVO:
        raise ValidationError("Solo se pueden cancelar cambios activos.")
    if cambio.turno_destino.inicio <= ahora:
        raise ValidationError("El turno de destino ya comenzó: el cambio no se puede cancelar.")
    return _cancelar(actor, cambio, motivo, "RF19", ahora)


# ---------------------------------------------------------------- RF10
def _suspender(actor, objeto, turnos_ids, estado, motivo, afectados):
    if estado not in ESTADOS_SUSPENSION:
        raise ValidationError("El estado debe ser Suspendido o Cancelado.")
    motivo = _texto_obligatorio(motivo, "Indicá el motivo.")
    origenes = set(afectados.values_list("turno_origen_id", flat=True))
    _bloquear_turnos(set(turnos_ids) | origenes)
    objeto = type(objeto).objects.select_for_update().get(pk=objeto.pk)
    previo = objeto.estado
    ahora = timezone.now()
    if previo == EstadoCronograma.CANCELADO:
        raise ValidationError("Ya está cancelado: no se puede modificar.")
    if previo == estado:
        raise ValidationError("Ya se encuentra en ese estado.")
    if isinstance(objeto, Turno) and objeto.fin <= ahora:
        raise ValidationError("El turno ya terminó.")
    objeto.estado = estado
    objeto.save(update_fields=["estado"])
    # Solo se cancelan los cambios cuyo destino todavía no ocurrió.
    cambios = list(
        afectados.filter(turno_destino__inicio__gt=ahora).select_for_update().order_by("pk")
    )
    pendientes = 0
    for cambio in cambios:
        _cancelar(actor, cambio, motivo, "RF10_cancelacion_sct", ahora)
        pendientes += cambio.reubicacion_pendiente
    registrar(
        actor, objeto, "RF10", {"estado": previo},
        {"estado": estado, "sct_cancelados": len(cambios), "pendientes_reubicacion": pendientes},
        motivo, catedra_de(objeto),
    )
    return {"cancelados": len(cambios), "pendientes": pendientes}


@transaction.atomic
def suspender_turno_y_cancelar_sct(actor, turno_id, estado, motivo):
    """Suspende o cancela un turno y cancela los SCT que iban hacia él (RF10)."""
    exigir_personal(actor)
    turno = turno_en_alcance(actor, turno_id)
    afectados = CambioTransitorio.objects.filter(estado=Estado.ACTIVO, turno_destino=turno)
    return _suspender(actor, turno, [turno.pk], estado, motivo, afectados)


@transaction.atomic
def suspender_actividad_y_cancelar_sct(actor, actividad_id, estado, motivo):
    """Suspende o cancela una actividad completa y cancela todos sus SCT activos (RF10)."""
    exigir_personal(actor)
    actividad = actividad_en_alcance(actor, actividad_id)
    turnos = list(Turno.objects.filter(actividad=actividad).values_list("pk", flat=True))
    afectados = CambioTransitorio.objects.filter(estado=Estado.ACTIVO, actividad=actividad)
    return _suspender(actor, actividad, turnos, estado, motivo, afectados)


# ---------------------------------------------------------------- RF20
def _turno_origen(inscripcion, actividad):
    turnos = list(Turno.objects.filter(
        actividad=actividad, es_recuperacion=False,
        turnocomision__comision=inscripcion.comision,
        turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
    ).distinct())
    if len(turnos) != 1:
        raise ValidationError("No se pudo determinar el turno habitual del estudiante para esa actividad.")
    return turnos[0]


@transaction.atomic
def crear_sct_excepcional(actor, inscripcion_id, turno_destino_id, justificacion):
    """Crea un SCT omitiendo el control de cupos (sobrecupo). Exige justificación (RF20)."""
    exigir_personal(actor)
    justificacion = _texto_obligatorio(justificacion, "Indicá la justificación del cambio.")
    try:
        destino = alcance(actor, Turno).select_related(
            "actividad__unidad__cursada__catedra",
        ).get(pk=turno_destino_id)
    except Turno.DoesNotExist:
        raise PermissionDenied
    inscripcion = Inscripcion.objects.select_related(
        "alumno__usuario", "comision",
    ).filter(pk=inscripcion_id).first()
    actividad = destino.actividad
    if (inscripcion is None or inscripcion.fecha_baja
            or inscripcion.cursada_id != actividad.unidad.cursada_id):
        raise ValidationError("La inscripción no está vigente en la cátedra del turno.")
    if inscripcion.alumno.desactivado_en:
        raise ValidationError("La cuenta del estudiante está desactivada.")
    if (destino.estado != EstadoCronograma.HABILITADO
            or actividad.estado != EstadoCronograma.HABILITADO):
        raise ValidationError("El turno de destino no está habilitado.")
    if destino.inicio <= timezone.now():
        raise ValidationError("El turno de destino ya comenzó.")
    origen = _turno_origen(inscripcion, actividad)
    if origen.pk == destino.pk:
        raise ValidationError("El turno de destino es el turno habitual del estudiante.")
    if destino.es_recuperacion and not TurnoComision.objects.filter(
        turno=destino, comision=inscripcion.comision,
        tipo_vinculo=TurnoComision.Vinculo.HABILITADA,
    ).exists():
        raise ValidationError("La comisión del estudiante no está habilitada para esa recuperación.")
    _bloquear_turnos([origen.pk, destino.pk])
    if CambioTransitorio.objects.select_for_update().filter(
        inscripcion=inscripcion, actividad=actividad, estado=Estado.ACTIVO,
    ).exists():
        raise ValidationError("El estudiante ya tiene un cambio activo para esta actividad.")
    plazas, disponible = cupos(destino)
    cambio = CambioTransitorio(
        inscripcion=inscripcion, actividad=actividad, turno_origen=origen,
        turno_destino=destino, creado_por=actor, es_excepcional=True,
        justificacion=justificacion,
    )
    cambio.full_clean()
    cambio.save()
    # Un cambio excepcional resuelve las reubicaciones pendientes de esa actividad.
    resueltos = list(CambioTransitorio.objects.filter(
        inscripcion=inscripcion, actividad=actividad, reubicacion_pendiente=True,
    ).exclude(pk=cambio.pk).values_list("pk", flat=True))
    if resueltos:
        CambioTransitorio.objects.filter(pk__in=resueltos).update(reubicacion_pendiente=False)
    registrar(
        actor, cambio, "RF20", None, {
            "inscripcion": inscripcion.pk, "turno_origen": origen.pk, "turno_destino": destino.pk,
            "sobrecupo": plazas < 1, "excede_limite_sct": disponible < 1,
            "reubicaciones_resueltas": resueltos,
        }, justificacion, actividad.unidad.cursada.catedra,
    )
    return cambio