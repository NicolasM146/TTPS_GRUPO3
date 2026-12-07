"""Panel de alertas del sistema y su configuración (RF25)."""
from django import forms
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from SCT.models import ConfiguracionAlertas
from SCT.services import alertas as servicio
from SCT.services.usuarios import registrar
from SCT.views.usuarios import restringida

CAMPOS_CONFIGURACION = (
    'cupo_fisico_activa', 'cupo_fisico_advertencia', 'cupo_fisico_critica',
    'cupo_sct_activa', 'cupo_sct_advertencia', 'cupo_sct_critica',
    'reubicacion_activa',
    'intentos_activa', 'intentos_limite', 'intentos_horas',
    'horizonte_dias',
)


def instantanea(config):
    """Valores serializables de la configuración, sin datos personales."""
    return {campo: getattr(config, campo) for campo in CAMPOS_CONFIGURACION}


class ConfiguracionAlertasForm(forms.ModelForm):
    class Meta:
        model = ConfiguracionAlertas
        fields = CAMPOS_CONFIGURACION
        labels = {
            'cupo_fisico_activa': 'Activar alerta de cupo físico',
            'cupo_fisico_advertencia': 'Advertencia (plazas libres)',
            'cupo_fisico_critica': 'Nivel crítico (plazas libres)',
            'cupo_sct_activa': 'Activar alerta de lugares para SCT',
            'cupo_sct_advertencia': 'Advertencia (lugares disponibles)',
            'cupo_sct_critica': 'Nivel crítico (lugares disponibles)',
            'reubicacion_activa': 'Activar alerta de reubicación pendiente',
            'intentos_activa': 'Activar alerta de solicitudes fallidas',
            'intentos_limite': 'Rechazos para considerar recurrente',
            'intentos_horas': 'Ventana de conteo (horas)',
            'horizonte_dias': 'Horizonte de revisión (días)',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if campo.widget.input_type == 'number':
                campo.widget.attrs['min'] = 1


GRUPOS = (
    ('Cupo físico', (
        'cupo_fisico_activa', 'cupo_fisico_advertencia', 'cupo_fisico_critica',
    ), ''),
    ('Lugares disponibles para SCT', (
        'cupo_sct_activa', 'cupo_sct_advertencia', 'cupo_sct_critica',
    ), 'Sólo aplica a los turnos con límite de SCT configurado, ya sea en el turno '
       'o en el valor por defecto de la cátedra.'),
    ('Reubicación pendiente', ('reubicacion_activa',), ''),
    ('Solicitudes fallidas recurrentes', (
        'intentos_activa', 'intentos_limite', 'intentos_horas',
    ), ''),
    ('Alcance', ('horizonte_dias',), ''),
)


def _grupos(formulario):
    grupos = []
    for titulo, nombres, nota in GRUPOS:
        interruptor = None
        numericos = []
        for nombre in nombres:
            campo = formulario[nombre]
            item = {
                'campo': campo,
                'interruptor': campo.field.widget.input_type == 'checkbox',
            }
            if item['interruptor']:
                interruptor = item
            else:
                numericos.append(item)
        grupos.append({
            'titulo': titulo,
            'nota': nota,
            'interruptor': interruptor,
            'numericos': numericos,
        })
    return grupos


@restringida(admin=True)
@require_safe
def panel(request):
    config = servicio.configuracion()
    cupo = servicio.alertas_cupo(config)
    reubicacion = list(servicio.alertas_reubicacion(config))
    intentos = servicio.alertas_intentos(config)
    if cupo:
        bloque_abierto = 'cupo'
    elif reubicacion:
        bloque_abierto = 'reubicacion'
    elif intentos:
        bloque_abierto = 'intentos'
    else:
        bloque_abierto = ''
    return render(request, 'alertas/panel.html', {
        'config': config,
        'resumen': servicio.resumen(config, cupo=cupo, reubicacion=reubicacion, intentos=intentos),
        'cupo': cupo,
        'reubicacion': reubicacion,
        'intentos': intentos,
        'bloque_abierto': bloque_abierto,
        'nivel_cupo': servicio.CRITICA if any(
            alerta['nivel'] == servicio.CRITICA for alerta in cupo
        ) else servicio.ADVERTENCIA,
    })


@restringida(admin=True)
@require_http_methods(['GET', 'POST'])
def configuracion(request):
    servicio.configuracion()  # garantiza que la fila única exista
    if request.method == 'POST':
        with transaction.atomic():
            instancia = ConfiguracionAlertas.objects.select_for_update().get(pk=1)
            antes = instantanea(instancia)
            formulario = ConfiguracionAlertasForm(request.POST, instance=instancia)
            if formulario.is_valid():
                config = formulario.save()
                registrar(request.user, config, 'RF25_configuracion', antes, instantanea(config))
                return redirect('SCT:alertas')
    else:
        formulario = ConfiguracionAlertasForm(instance=servicio.configuracion())
    return render(request, 'alertas/configuracion.html', {
        'formulario': formulario,
        'grupos': _grupos(formulario),
    })
