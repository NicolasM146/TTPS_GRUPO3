from django import forms
from django.core.exceptions import ValidationError


class FiltroHistorialForm(forms.Form):
    """RF14: el historial se filtra por rango de fechas de solicitud."""
    desde = forms.DateField(label="Desde", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            raise ValidationError("La fecha desde debe ser anterior o igual a la fecha hasta.")
        return datos