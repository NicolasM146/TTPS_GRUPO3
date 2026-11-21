"""Consulta de solo lectura del registro de auditoría (RF27)."""
from django import forms
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.http import require_safe

from SCT.models import EventoAuditoria
from SCT.views.usuarios import restringida

ACCIONES = {
    'RF01': 'Importación de padrón',
    'RF01_fila': 'Actualización de alumno desde padrón',
    'RF02': 'Configuración de cátedra',
    'RF03': 'Activación de cuenta',
    'RF03_solicitud': 'Solicitud de registro de alumno',
    'RF07': 'Recuperación de contraseña',
    'RF08.3': 'Edición de usuario o alumno',
    'RF08.4': 'Desactivación de cuenta',
    'RF21': 'Baja de alumno',
    'RF21_cancelacion_sct': 'Cancelación de cambio por baja de alumno',
    'alta_academica': 'Alta académica',
    'edicion_academica': 'Edición académica',
    'baja_actividad': 'Baja de actividad',
    'carga_demo': 'Carga de datos de demostración',
    'carga_datos_prueba': 'Carga de datos de prueba',
}


def nombre_accion(evento):
    if evento.operacion == 'RF08.2':
        if isinstance(evento.despues, dict) and evento.despues.get('rol') == 'alumno':
            return 'Alta de alumno'
        return 'Alta de usuario'
    return ACCIONES.get(evento.operacion, evento.operacion.replace('_', ' ').capitalize())


class FiltrosAuditoria(forms.Form):
    desde = forms.DateField(label='Desde', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    hasta = forms.DateField(label='Hasta', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    operacion = forms.ChoiceField(label='Tipo de acción', required=False)
    actor = forms.CharField(label='Usuario', max_length=150, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        codigos = EventoAuditoria.objects.exclude(operacion='').order_by().values_list('operacion', flat=True).distinct()
        opciones = []
        for codigo in codigos:
            if codigo == 'RF08.2':
                opciones.extend([('alta_usuario', 'Alta de usuario'), ('alta_alumno', 'Alta de alumno')])
            else:
                opciones.append((codigo, ACCIONES.get(codigo, codigo.replace('_', ' ').capitalize())))
        self.fields['operacion'].choices = [('', 'Todas las acciones')] + sorted(opciones, key=lambda item: item[1])

    def clean(self):
        datos = super().clean()
        if datos.get('desde') and datos.get('hasta') and datos['desde'] > datos['hasta']:
            raise ValidationError('La fecha desde debe ser anterior o igual a la fecha hasta.')
        return datos


@restringida(admin=True)
@require_safe
def registro(request):
    formulario = FiltrosAuditoria(request.GET)
    eventos = EventoAuditoria.objects.select_related('actor', 'catedra').order_by('-fecha', '-pk')
    if formulario.is_valid():
        datos = formulario.cleaned_data
        if datos['desde']:
            eventos = eventos.filter(fecha__date__gte=datos['desde'])
        if datos['hasta']:
            eventos = eventos.filter(fecha__date__lte=datos['hasta'])
        accion = datos['operacion']
        if accion == 'alta_alumno':
            eventos = eventos.filter(operacion='RF08.2', despues__rol='alumno')
        elif accion == 'alta_usuario':
            eventos = eventos.filter(operacion='RF08.2').filter(
                Q(despues__rol__isnull=True) | ~Q(despues__rol='alumno')
            )
        elif accion:
            eventos = eventos.filter(operacion=accion)
        if datos['actor']:
            texto = datos['actor']
            filtro = Q(actor__username__icontains=texto) | Q(actor__email__icontains=texto) | Q(actor__first_name__icontains=texto) | Q(actor__last_name__icontains=texto)
            if 'sistema'.startswith(texto.casefold()):
                filtro |= Q(actor__isnull=True)
            eventos = eventos.filter(filtro)
    else:
        eventos = eventos.none()
    pagina = Paginator(eventos, 12).get_page(request.GET.get('pagina'))
    for evento in pagina:
        evento.accion_descriptiva = nombre_accion(evento)
    consulta = request.GET.copy()
    consulta.pop('pagina', None)
    return render(request, 'auditoria/registro.html', {'formulario': formulario, 'pagina': pagina, 'consulta': consulta.urlencode()})
