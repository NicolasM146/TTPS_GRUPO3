"""Movimientos de cambios transitorios por alumno (RF18)."""
from django import forms
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from SCT.models import PerfilUsuario
from SCT.services import movimientos as servicio
from SCT.views.usuarios import restringida


class FiltrosMovimientos(forms.Form):
    desde = forms.DateField(label='Desde', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    hasta = forms.DateField(label='Hasta', required=False, widget=forms.DateInput(attrs={'type': 'date'}))

    def clean(self):
        datos = super().clean()
        if datos.get('desde') and datos.get('hasta') and datos['desde'] > datos['hasta']:
            raise ValidationError('La fecha desde debe ser anterior o igual a la fecha hasta.')
        return datos


@restringida(admin=True)
@require_safe
def alumno(request, pk):
    alumno = get_object_or_404(
        PerfilUsuario.objects.select_related('usuario'),
        pk=pk, rol=PerfilUsuario.Rol.ALUMNO,
    )
    formulario = FiltrosMovimientos(request.GET)
    if formulario.is_valid():
        datos = formulario.cleaned_data
        cambios = servicio.historial(alumno, desde=datos['desde'], hasta=datos['hasta'])
    else:
        cambios = servicio.historial(alumno).none()
    pagina = Paginator(cambios, 15).get_page(request.GET.get('pagina'))
    consulta = request.GET.copy()
    consulta.pop('pagina', None)
    return render(request, 'movimientos/alumno.html', {
        'alumno': alumno,
        'formulario': formulario,
        'pagina': pagina,
        'consulta': consulta.urlencode(),
    })
