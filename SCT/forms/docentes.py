from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from SCT.forms.academico import etiqueta
from SCT.models import AsignacionDocente, Comision, PerfilUsuario, Turno, Unidad
from SCT.services.academico import alcance


class FiltroTurnosForm(forms.Form):
    desde = forms.DateField(label="Desde", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            raise ValidationError("La fecha desde debe ser anterior o igual a la fecha hasta.")
        return datos


class AsignacionForm(forms.Form):
    """RF22. Las reglas de negocio las valida el servicio; acá solo se eligen los datos."""
    docente = forms.ModelChoiceField(label="Docente", queryset=PerfilUsuario.objects.none(),
                                     empty_label="Seleccioná un docente")
    comision = forms.ModelChoiceField(label="Comisión", queryset=Comision.objects.none(),
                                      empty_label="Seleccioná una comisión")
    unidad = forms.ModelChoiceField(label="Unidad temática", queryset=Unidad.objects.none(),
                                    empty_label="Seleccioná una unidad")
    modalidad = forms.ChoiceField(label="Modalidad", choices=AsignacionDocente.Modalidad.choices)
    turno = forms.ModelChoiceField(
        label="Turno (solo rotativa)", queryset=Turno.objects.none(), required=False,
        empty_label="Sin turno (asignación fija)",
        help_text="La asignación fija abarca toda la unidad. La rotativa requiere un turno.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["docente"].queryset = PerfilUsuario.objects.filter(
            rol=PerfilUsuario.Rol.DOCENTE, desactivado_en__isnull=True,
        ).select_related("usuario").order_by("usuario__last_name", "usuario__first_name")
        self.fields["docente"].label_from_instance = lambda p: (
            f"{p.usuario.last_name}, {p.usuario.first_name} · {p.correo}"
        )
        self.fields["comision"].queryset = Comision.objects.select_related(
            "cursada__catedra",
        ).order_by("cursada__catedra__nombre", "numero")
        self.fields["comision"].label_from_instance = etiqueta
        self.fields["unidad"].queryset = Unidad.objects.select_related(
            "cursada__catedra",
        ).order_by("cursada__catedra__nombre", "numero")
        self.fields["unidad"].label_from_instance = etiqueta
        self.fields["turno"].queryset = Turno.objects.select_related(
            "actividad__unidad__cursada__catedra",
        ).order_by("-inicio")
        self.fields["turno"].label_from_instance = etiqueta


class MotivoForm(forms.Form):
    motivo = forms.CharField(label="Motivo", max_length=1000,
                             widget=forms.Textarea(attrs={"rows": 3}))


class SuspensionForm(MotivoForm):
    """RF10: el turno o la actividad pasa a Suspendido o Cancelado."""
    estado = forms.ChoiceField(label="Nuevo estado", choices=[
        ("suspendido", "Suspendido"), ("cancelado", "Cancelado"),
    ])
    field_order = ["estado", "motivo"]


class ExcepcionalForm(forms.Form):
    """RF20: cambio forzado con sobrecupo. La justificación es obligatoria."""
    legajo = forms.CharField(label="Legajo del estudiante", max_length=30)
    turno = forms.ModelChoiceField(label="Turno de destino", queryset=Turno.objects.none(),
                                   empty_label="Seleccioná un turno")
    justificacion = forms.CharField(label="Justificación", max_length=1000,
                                    widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["turno"].queryset = alcance(actor, Turno).filter(
            estado="habilitado", actividad__estado="habilitado", inicio__gt=timezone.now(),
        ).select_related(
            "actividad__unidad__cursada__catedra",
        ).prefetch_related("turnocomision_set__comision").order_by("inicio", "pk")
        self.fields["turno"].label_from_instance = self._etiqueta_turno

    @staticmethod
    def _etiqueta_turno(turno):
        comisiones = ", ".join(
            str(n) for n in sorted(v.comision.numero for v in turno.turnocomision_set.all())
        )
        return (
            f"{turno.actividad.unidad.cursada.catedra.nombre} · {turno.actividad.nombre} · "
            f"{timezone.localtime(turno.inicio):%d/%m %H:%M} · {turno.aula} · Com. {comisiones}"
        )