from django import forms
from django.contrib.auth.password_validation import validate_password, password_validators_help_text_html
from django.core.exceptions import ValidationError

from SCT.models import Catedra, Comision, Cursada, PerfilUsuario
from SCT.services.academico import catedras_visibles


class AccesoForm(forms.Form):
    identificador = forms.CharField(label="Legajo o correo", max_length=254,
                                   widget=forms.TextInput(attrs={"autocomplete": "username"}))
    password = forms.CharField(label="Contraseña", strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class PasswordForm(forms.Form):
    password = forms.CharField(label="Nueva contraseña", strip=False, widget=forms.PasswordInput,
                               help_text=password_validators_help_text_html())
    confirmacion = forms.CharField(label="Confirmar contraseña", strip=False, widget=forms.PasswordInput)

    def clean(self):
        datos = super().clean()
        if datos.get("password") != datos.get("confirmacion"):
            self.add_error("confirmacion", "Las contraseñas no coinciden.")
        if datos.get("password"):
            validate_password(datos["password"])
        return datos


class RegistroForm(PasswordForm):
    legajo = forms.CharField(label="Legajo", max_length=30)
    field_order = ["legajo", "password", "confirmacion"]


class RecuperacionForm(forms.Form):
    identificador = forms.CharField(label="Legajo o correo registrado", max_length=254)


class CuentaForm(forms.Form):
    nombre = forms.CharField(max_length=150)
    apellido = forms.CharField(max_length=150)
    correo = forms.EmailField()
    rol = forms.ChoiceField(label="Rol", choices=[('', 'Seleccionar una opción'), *PerfilUsuario.Rol.choices])
    legajo = forms.RegexField(regex=r"\A[0-9]+/[0-9]+\Z", max_length=30, required=False,
                              error_messages={"invalid": "Ingresá el legajo con el formato 25853/6."})
    catedras = forms.ModelMultipleChoiceField(label="Cátedras del docente", queryset=Catedra.objects.all(), required=False)
    comisiones = forms.ModelMultipleChoiceField(label="Comisiones del estudiante (una por cátedra)", queryset=Comision.objects.filter(cursada__desactivada_en__isnull=True).select_related("cursada__catedra"), required=False,
                                               help_text="Desmarcá las comisiones de las cátedras que ya no correspondan. Las bajas conservan el historial.")
    motivo_baja = forms.CharField(
        label="Motivo de las bajas", required=False, max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Obligatorio si desmarcás una comisión vigente.",
    )

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if actor is not None:
            visibles = catedras_visibles(actor)
            self.fields["catedras"].queryset = visibles.order_by("nombre", "pk")
            self.fields["comisiones"].queryset = Comision.objects.filter(
                cursada__desactivada_en__isnull=True,
                cursada__catedra__in=visibles,
            ).select_related("cursada__catedra").order_by(
                "cursada__catedra__nombre", "-cursada__periodo", "numero",
            )

    def clean(self):
        datos = super().clean()
        if datos.get("rol") != PerfilUsuario.Rol.ALUMNO:
            return datos
        comisiones_iniciales = {str(pk) for pk in self.initial.get("comisiones", [])}
        comisiones_seleccionadas = {str(comision.pk) for comision in datos.get("comisiones", [])}
        if comisiones_iniciales - comisiones_seleccionadas and not datos.get("motivo_baja", "").strip():
            self.add_error("motivo_baja", "Indicá el motivo para registrar la baja de inscripción.")
        return datos


class ImportacionForm(forms.Form):
    cursada = forms.ModelChoiceField(label="Cursada", queryset=Cursada.objects.none(), empty_label="Seleccionar una opción")
    archivo = forms.FileField(label="Padrón CSV", widget=forms.ClearableFileInput(attrs={"accept": ".csv"}),
                              help_text="UTF-8, separado por coma o punto y coma. Columnas: legajo, apellido, nombre, correo/email, comision. DNI opcional. Las comisiones que no existan se crean automáticamente con el número indicado.")

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cursada"].queryset = (
            Cursada.objects.filter(
                catedra__in=catedras_visibles(actor),
                desactivada_en__isnull=True,
            )
            .select_related("catedra")
            .order_by("-pk")
        )


class FiltrosPadronForm(forms.Form):
    buscar = forms.CharField(label="Buscar estudiantes", required=False, max_length=200)
    catedras = forms.ModelMultipleChoiceField(
        label="Cátedras", queryset=Catedra.objects.none(), required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    legajo = forms.RegexField(regex=r"\A[0-9]+/[0-9]+\Z", required=False, max_length=30,
                              error_messages={"invalid": "Ingresá el legajo con el formato 25853/6."})
    nombre = forms.CharField(label="Apellido o nombre", required=False, max_length=150)
    desde = forms.DateField(label="Alta desde", required=False, input_formats=["%Y-%m-%d"])
    hasta = forms.DateField(label="Alta hasta", required=False, input_formats=["%Y-%m-%d"])

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catedras"].queryset = catedras_visibles(actor).order_by("nombre", "pk")
    
    def catedras_filtradas(self):
        """Cátedras a consultar: las elegidas o, si no hay ninguna, todas las visibles."""
        elegidas = self.cleaned_data.get("catedras") if hasattr(self, "cleaned_data") else None
        return elegidas if elegidas else self.fields["catedras"].queryset

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            raise ValidationError("La fecha desde debe ser anterior o igual a la fecha hasta.")
        return datos
    
class MotivoForm(forms.Form):
    motivo = forms.CharField(label="Motivo", max_length=1000, widget=forms.Textarea(attrs={"rows": 3}))


class BajaInscripcionForm(MotivoForm):
    catedra = forms.ChoiceField(label="Cátedra")

    def __init__(self, *args, inscripciones, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catedra"].choices = [("todas", "Todas")] + [
            (str(i.pk), i.cursada.catedra.nombre) for i in inscripciones
        ]
