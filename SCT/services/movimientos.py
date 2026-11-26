"""Consultas de movimientos de cambios transitorios por alumno (RF18)."""
from SCT.models import CambioTransitorio


def historial(alumno, desde=None, hasta=None):
    """Cambios del alumno, del más reciente al más antiguo.

    Filtra opcionalmente por fecha de solicitud (inclusiva en ambos extremos).
    Incluye origen, destino y responsables para mostrarlos sin consultas extra.
    """
    cambios = (
        CambioTransitorio.objects
        .filter(inscripcion__alumno=alumno)
        .select_related(
            "inscripcion__comision",
            "actividad__tipo",
            "actividad__unidad",
            "turno_origen",
            "turno_destino",
            "creado_por",
            "cancelado_por",
        )
        .prefetch_related("turno_destino__comisiones")
        .order_by("-fecha_solicitud", "-pk")
    )
    if desde:
        cambios = cambios.filter(fecha_solicitud__date__gte=desde)
    if hasta:
        cambios = cambios.filter(fecha_solicitud__date__lte=hasta)
    return cambios
