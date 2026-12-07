"""Métricas de uso del sistema por período (RF24)."""
from django.db.models import Count, Q
from django.utils import timezone

from SCT.models import CambioTransitorio, Cursada

ESTADO = CambioTransitorio.Estado


def cursadas():
    """Cursadas disponibles para el filtro, ordenadas por cátedra y período."""
    return Cursada.objects.select_related("catedra").order_by(
        "catedra__nombre", "periodo",
    )


def _filtrar(cursada=None, desde=None, hasta=None):
    cambios = CambioTransitorio.objects.all()
    if cursada:
        cambios = cambios.filter(inscripcion__cursada=cursada)
    if desde:
        cambios = cambios.filter(fecha_solicitud__date__gte=desde)
    if hasta:
        cambios = cambios.filter(fecha_solicitud__date__lte=hasta)
    return cambios


def resumen(cursada=None, desde=None, hasta=None):
    """Totales del período según RF24.

    ``efectivos`` cuenta solo los cambios no cancelados cuyo turno de destino ya
    terminó. Un SCT activo con turno futuro todavía no es efectivo: la clase no
    ocurrió. Tampoco alcanza con que el estado diga ``efectivo``: la fecha del
    turno se comprueba igual (D33).

    ``activos`` sigue D23: solo los cambios vigentes cuyo turno de destino no
    terminó. ``efectivos_registrados`` y ``activos_vencidos`` quedan como señales
    de calidad de datos; ``con_turno_realizado`` es el mismo valor que
    ``efectivos``.
    """
    ahora = timezone.now()
    totales = _filtrar(cursada, desde, hasta).aggregate(
        solicitados=Count("pk"),
        activos=Count("pk", filter=Q(
            estado=ESTADO.ACTIVO, turno_destino__fin__gt=ahora,
        )),
        efectivos_registrados=Count("pk", filter=Q(estado=ESTADO.EFECTIVO)),
        activos_vencidos=Count("pk", filter=Q(
            estado=ESTADO.ACTIVO, turno_destino__fin__lte=ahora,
        )),
        efectivos=Count("pk", filter=Q(
            estado__in=[ESTADO.ACTIVO, ESTADO.EFECTIVO],
            turno_destino__fin__lte=ahora,
        )),
        cancelados_alumno=Count("pk", filter=Q(estado=ESTADO.CANCELADO_ALUMNO)),
        cancelados_admin=Count("pk", filter=Q(estado=ESTADO.CANCELADO_ADMIN)),
    )
    totales["con_turno_realizado"] = totales["efectivos"]
    totales["cancelados"] = totales["cancelados_alumno"] + totales["cancelados_admin"]
    return totales


def resumen_vacio():
    """Totales en cero para un filtro inválido, con las mismas claves que ``resumen``."""
    return {
        "solicitados": 0,
        "activos": 0,
        "efectivos_registrados": 0,
        "activos_vencidos": 0,
        "con_turno_realizado": 0,
        "cancelados_alumno": 0,
        "cancelados_admin": 0,
        "cancelados": 0,
        "efectivos": 0,
    }


def por_cursada(cursada=None, desde=None, hasta=None):
    """Mismos totales agrupados por cursada (cátedra y período)."""
    ahora = timezone.now()
    filas = (
        _filtrar(cursada, desde, hasta)
        .values(
            "inscripcion__cursada__catedra__nombre",
            "inscripcion__cursada__periodo",
        )
        .annotate(
            solicitados=Count("pk"),
            efectivos=Count("pk", filter=Q(
                estado__in=[ESTADO.ACTIVO, ESTADO.EFECTIVO],
                turno_destino__fin__lte=ahora,
            )),
            cancelados_alumno=Count("pk", filter=Q(estado=ESTADO.CANCELADO_ALUMNO)),
            cancelados_admin=Count("pk", filter=Q(estado=ESTADO.CANCELADO_ADMIN)),
        )
        .order_by(
            "inscripcion__cursada__catedra__nombre",
            "inscripcion__cursada__periodo",
        )
    )
    filas = list(filas)
    for fila in filas:
        fila["etiqueta"] = (
            f"{fila['inscripcion__cursada__catedra__nombre']} · "
            f"{fila['inscripcion__cursada__periodo']}"
        )
    return filas
