"""Panel de estadísticas de uso del sistema (RF24)."""
from django import forms
from django.core.exceptions import ValidationError
from django.shortcuts import render
from django.views.decorators.http import require_safe

from SCT.services import estadisticas as servicio
from SCT.views.usuarios import restringida


class FiltrosEstadisticas(forms.Form):
    cursada = forms.ModelChoiceField(
        label='Cursada', queryset=None, required=False, empty_label='Todas las cursadas',
    )
    desde = forms.DateField(label='Desde', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    hasta = forms.DateField(label='Hasta', required=False, widget=forms.DateInput(attrs={'type': 'date'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cursada'].queryset = servicio.cursadas()

    def clean(self):
        datos = super().clean()
        if datos.get('desde') and datos.get('hasta') and datos['desde'] > datos['hasta']:
            raise ValidationError('La fecha desde debe ser anterior o igual a la fecha hasta.')
        return datos


@restringida(admin=True)
@require_safe
def panel(request):
    formulario = FiltrosEstadisticas(request.GET)
    if formulario.is_valid():
        datos = formulario.cleaned_data
        totales = servicio.resumen(datos['cursada'], datos['desde'], datos['hasta'])
        filas = servicio.por_cursada(datos['cursada'], datos['desde'], datos['hasta'])
        filtro_cursada = datos['cursada']
    else:
        # Rango inválido u otro error de filtro: no mostrar métricas que no
        # correspondan a lo pedido, igual que auditoría y movimientos (3.1).
        totales = servicio.resumen_vacio()
        filas = []
        filtro_cursada = None
    return render(request, 'estadisticas/panel.html', {
        'formulario': formulario,
        'totales': totales,
        'filas': filas,
        'filtro_cursada': filtro_cursada,
    })
