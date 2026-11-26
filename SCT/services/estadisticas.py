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

    ``efectivos`` es la definición del SRS: solicitados menos cancelados. Es
    equivalente a la suma de los estados no cancelados, por lo que no depende
    de que alguien marque los cambios como efectivos.
    """
    totales = _filtrar(cursada, desde, hasta).aggregate(
        solicitados=Count("pk"),
        activos=Count("pk", filter=Q(estado=ESTADO.ACTIVO)),
        efectivos_registrados=Count("pk", filter=Q(estado=ESTADO.EFECTIVO)),
        cancelados_alumno=Count("pk", filter=Q(estado=ESTADO.CANCELADO_ALUMNO)),
        cancelados_admin=Count("pk", filter=Q(estado=ESTADO.CANCELADO_ADMIN)),
        activos_vencidos=Count("pk", filter=Q(
            estado=ESTADO.ACTIVO, turno_destino__fin__lt=timezone.now(),
        )),
    )
    totales["cancelados"] = totales["cancelados_alumno"] + totales["cancelados_admin"]
    totales["efectivos"] = totales["solicitados"] - totales["cancelados"]
    return totales


def por_cursada(cursada=None, desde=None, hasta=None):
    """Mismos totales agrupados por cursada (cátedra y período)."""
    filas = (
        _filtrar(cursada, desde, hasta)
        .values(
            "inscripcion__cursada__catedra__nombre",
            "inscripcion__cursada__periodo",
        )
        .annotate(
            solicitados=Count("pk"),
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
        fila["efectivos"] = (
            fila["solicitados"] - fila["cancelados_alumno"] - fila["cancelados_admin"]
        )
        fila["etiqueta"] = (
            f"{fila['inscripcion__cursada__catedra__nombre']} · "
            f"{fila['inscripcion__cursada__periodo']}"
        )
    return filas
