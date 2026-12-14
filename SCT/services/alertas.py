"""Alertas automáticas del sistema (RF25).

Las alertas se calculan en el momento, sin almacenar estado: los umbrales se
leen de la configuración global y los datos salen de los turnos, los cambios
transitorios y las solicitudes rechazadas.
"""
from datetime import timedelta

from django.db.models import Count, Max
from django.utils import timezone

from SCT.models import ConfiguracionAlertas, CambioTransitorio, IntentoFallidoSCT, Turno
from SCT.services.academico import cupos

CRITICA = 'critica'
ADVERTENCIA = 'advertencia'
NIVELES = {ADVERTENCIA: 1, CRITICA: 2}

MOTIVO_CUPO_FISICO = 'cupo_fisico'
MOTIVO_CUPO_SCT = 'cupo_sct'


def configuracion():
    """Devuelve la fila única de configuración, creándola con los valores por defecto."""
    return ConfiguracionAlertas.objects.get_or_create(pk=1)[0]


def _nivel(lugares, advertencia, critica):
    if lugares <= critica:
        return CRITICA
    if lugares <= advertencia:
        return ADVERTENCIA
    return None


def _limite_sct(turno):
    limite = turno.limite_sct
    if limite is None:
        limite = turno.actividad.unidad.cursada.catedra.limite_sct_por_defecto
    return limite


def alertas_cupo(config=None, ahora=None):
    """Turnos futuros con pocos lugares físicos o pocos lugares para SCT.

    Sólo se consideran turnos y actividades habilitados dentro del horizonte
    configurado: los turnos suspendidos o pasados no son accionables.
    """
    config = config or configuracion()
    if not config.cupo_fisico_activa and not config.cupo_sct_activa:
        return []
    ahora = ahora or timezone.now()
    hasta = ahora + timedelta(days=config.horizonte_dias)
    turnos = (
        Turno.objects.filter(
            inicio__gte=ahora, inicio__lte=hasta, estado='habilitado',
            actividad__estado='habilitado',
            actividad__unidad__cursada__desactivada_en__isnull=True,
        )
        .select_related('actividad__tipo', 'actividad__unidad__cursada__catedra')
        .prefetch_related('comisiones')
        .order_by('inicio', 'pk')
    )
    alertas = []
    for turno in turnos:
        plazas, disponible = cupos(turno)
        motivos = []
        if config.cupo_fisico_activa:
            nivel = _nivel(plazas, config.cupo_fisico_advertencia, config.cupo_fisico_critica)
            if nivel:
                motivos.append({
                    'tipo': MOTIVO_CUPO_FISICO, 'nivel': nivel,
                    'lugares': max(0, plazas), 'sobrecupo': plazas < 0,
                })
        if config.cupo_sct_activa and _limite_sct(turno) is not None:
            nivel = _nivel(disponible, config.cupo_sct_advertencia, config.cupo_sct_critica)
            if nivel:
                motivos.append({
                    'tipo': MOTIVO_CUPO_SCT, 'nivel': nivel,
                    'lugares': disponible, 'sobrecupo': False,
                })
        if motivos:
            alertas.append({
                'turno': turno,
                'motivos': motivos,
                'nivel': max(motivos, key=lambda motivo: NIVELES[motivo['nivel']])['nivel'],
            })
    alertas.sort(key=lambda alerta: (-NIVELES[alerta['nivel']], alerta['turno'].inicio))
    return alertas


def alertas_reubicacion(config=None):
    """Cambios cancelados que quedaron sin lugar en su turno de origen."""
    config = config or configuracion()
    if not config.reubicacion_activa:
        return []
    return (
        CambioTransitorio.objects.filter(reubicacion_pendiente=True)
        .select_related(
            'inscripcion__alumno__usuario', 'actividad', 'turno_origen', 'turno_destino',
        )
        .order_by('-fecha_cancelacion', '-pk')
    )


def alertas_intentos(config=None, ahora=None):
    """Combinaciones de alumno y actividad con rechazos repetidos en la ventana."""
    config = config or configuracion()
    if not config.intentos_activa:
        return []
    ahora = ahora or timezone.now()
    desde = ahora - timedelta(hours=config.intentos_horas)
    filas = (
        IntentoFallidoSCT.objects.filter(fecha__gte=desde, fecha__lte=ahora)
        .values(
            'alumno_id', 'actividad_id',
            'alumno__legajo',
            'alumno__usuario__first_name', 'alumno__usuario__last_name',
            'actividad__nombre',
            'actividad__unidad__cursada__catedra__nombre',
            'actividad__unidad__numero',
        )
        .annotate(intentos=Count('pk'), ultimo=Max('fecha'))
        .filter(intentos__gte=config.intentos_limite)
        .order_by('-intentos', 'alumno__legajo', 'actividad__nombre')
    )
    return list(filas)


def resumen(config=None, ahora=None, cupo=None, reubicacion=None, intentos=None):
    """Cantidades por bloque, para el encabezado del panel.

    Acepta los listados ya calculados para no repetir las consultas.
    """
    config = config or configuracion()
    cupo = alertas_cupo(config, ahora) if cupo is None else cupo
    reubicacion = alertas_reubicacion(config) if reubicacion is None else reubicacion
    intentos = alertas_intentos(config, ahora) if intentos is None else intentos
    return {
        'cupo': len(cupo),
        'cupo_criticas': sum(1 for alerta in cupo if alerta['nivel'] == CRITICA),
        'reubicacion': len(reubicacion),
        'intentos': len(intentos),
    }
