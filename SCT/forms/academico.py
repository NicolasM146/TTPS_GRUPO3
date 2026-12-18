from datetime import datetime

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from SCT.models import (
    Actividad, Catedra, Comision, Cursada, Inscripcion, MembresiaDocente,
    PerfilUsuario, Turno, Unidad,
)
from SCT.services.academico import MODELOS, alcance, alcance_activo, es_admin


class FormularioAcademico(forms.ModelForm):
    def __init__(self, *args, user, catedra=None, **kwargs):
        self.catedra = catedra
        super().__init__(*args, **kwargs)
        self.user = user
        for nombre, campo in self.fields.items():
            if (
                isinstance(campo, forms.ModelChoiceField)
                and not isinstance(campo, forms.ModelMultipleChoiceField)
                and nombre != "docente_asignado"
            ):
                campo.queryset = (
                    alcance(user, campo.queryset.model)
                    if self.instance.pk
                    else alcance_activo(user, campo.queryset.model)
                )
                campo.label_from_instance = etiqueta
                campo.empty_label = "Seleccionar una opción"
            if isinstance(campo, forms.DateTimeField):
                campo.widget = forms.DateTimeInput(
                    format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"},
                )
                campo.input_formats = ["%Y-%m-%dT%H:%M"]
            elif isinstance(campo, forms.DateField):
                campo.widget = forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
        etiquetas = {
            "codigo": "Código",
            "anticipacion_minutos": "Minutos antes de la clase para cancelar un SCT",
            "dias_apertura": "Días de anticipación para visualizar la unidad y habilitar SCT",
            "limite_sct_por_defecto": "Límite de ingresos SCT por defecto",
            "numero": "Número", "periodo": "Período académico", "cursada": "Cursada",
            "fecha_cierre": "Fecha de cierre (opcional)",
            "anticipacion_minutos_sct": "Minutos antes de la clase para cancelar un SCT (opcional)",
            "dias_anticipacion_visualizacion": "Días de anticipación para visualizar la unidad y habilitar SCT (opcional)",
            "limite_sct": "Límite de ingresos SCT (opcional)",
        }
        for nombre, texto in etiquetas.items():
            if nombre in self.fields:
                self.fields[nombre].label = texto
        if isinstance(self.instance, Cursada):
            self.fields["fecha_cierre"].help_text = (
                "Si la indicás, una vez pasada esa fecha el sistema recordará desactivar la cursada."
            )
        if isinstance(self.instance, Comision):
            campo = self.fields["numero"]
            campo.min_value = 1
            campo.validators = [
                *[v for v in campo.validators if not isinstance(v, MinValueValidator)],
                MinValueValidator(1),
            ]
            campo.error_messages = {
                **campo.error_messages,
                "min_value": "Ingresá un número entero positivo.",
                "invalid": "Ingresá un número entero positivo.",
            }
            campo.widget.attrs.update({"min": 1, "step": 1, "inputmode": "numeric"})
            campo.help_text = "Solo números enteros positivos (1, 2, 3…)."
        if "descripcion" in self.fields:
            self.fields["descripcion"].widget.attrs.setdefault("rows", 3)
        if isinstance(self.instance, Catedra):
            for nombre in ("anticipacion_minutos", "dias_apertura", "limite_sct_por_defecto"):
                self.fields[nombre].required = True
            self.fields["anticipacion_minutos"].help_text = (
                "El estudiante puede cancelar un SCT hasta esta cantidad de minutos antes del inicio de la clase."
            )
            self.fields["dias_apertura"].help_text = (
                "La unidad se muestra y su ventana de SCT abre esa cantidad de días antes del inicio."
            )
        if isinstance(self.instance, Unidad):
            self.fields["anticipacion_minutos_sct"].help_text = (
                "El estudiante puede cancelar un SCT hasta esta cantidad de minutos antes "
                "del inicio de la clase. Si no se completa, se usa el valor de la cátedra."
            )
            self.fields["dias_anticipacion_visualizacion"].help_text = (
                "La unidad se muestra y su ventana de SCT abre esa cantidad de días antes del inicio. "
                "Si no se completa, se usa el valor de la cátedra."
            )
        if isinstance(self.instance, Turno):
            self.fields["comisiones"].label = "Comisiones"
            self.fields["comisiones"].required = True
            self.fields["comisiones"].help_text = (
                "Marcá una o más comisiones de esta cátedra. "
                "En recuperaciones, solo esas comisiones podrán elegir el turno."
            )
            self.fields["comisiones"].widget = forms.CheckboxSelectMultiple(
                attrs={"class": "selector-comisiones"},
            )
            if self.instance.pk:
                self.initial["comisiones"] = self.instance.comisiones.all()
                inicio = timezone.localtime(self.instance.inicio)
                fin = timezone.localtime(self.instance.fin)
                self.initial.update({
                    "dia": inicio.date(), "hora_inicio": inicio.time(), "hora_fin": fin.time(),
                })

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()
        if isinstance(self.instance, Catedra):
            existentes = Catedra.objects.annotate(nombre_normalizado=Lower("nombre")).filter(
                nombre_normalizado=nombre.lower(),
            )
            if self.instance.pk:
                existentes = existentes.exclude(pk=self.instance.pk)
            if existentes.exists():
                raise ValidationError("Ya existe una cátedra con ese nombre.")
        return nombre

    def clean(self):
        datos = super().clean()
        obj = self.instance
        if isinstance(obj, Unidad):
            inicio, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
            if inicio and fin and fin < inicio:
                self.add_error("fecha_fin", "La fecha final debe ser igual o posterior al inicio.")
            if obj.pk and inicio and fin and Turno.objects.filter(
                actividad__unidad=obj,
            ).filter(Q(inicio__date__lt=inicio) | Q(fin__date__gt=fin)).exists():
                raise ValidationError("Las fechas dejarían turnos existentes fuera de la unidad.")
        if not isinstance(obj, Turno):
            return datos
        dia = datos.get("dia")
        hora_inicio, hora_fin = datos.get("hora_inicio"), datos.get("hora_fin")
        if dia and hora_inicio and hora_fin:
            inicio = timezone.make_aware(
                datetime.combine(dia, hora_inicio), timezone.get_current_timezone(),
            )
            fin = timezone.make_aware(
                datetime.combine(dia, hora_fin), timezone.get_current_timezone(),
            )
            datos["inicio"], datos["fin"] = inicio, fin
            obj.inicio, obj.fin = inicio, fin
        else:
            inicio = fin = None
        actividad = datos.get("actividad")
        comisiones = datos.get("comisiones")
        if not (inicio and fin and actividad and comisiones):
            return datos
        if fin <= inicio:
            self.add_error("hora_fin", "El horario de fin debe ser posterior al inicio.")
        unidad = actividad.unidad
        if timezone.localdate(inicio) < unidad.fecha_inicio or timezone.localdate(fin) > unidad.fecha_fin:
            self.add_error("dia", "El turno debe estar dentro de las fechas de la unidad.")
        if comisiones.exclude(cursada=unidad.cursada).exists():
            self.add_error("comisiones", "Todas las comisiones deben ser de la cátedra de la actividad.")
        otros = Turno.objects.filter(
            inicio__lt=fin, fin__gt=inicio, estado="habilitado",
            actividad__estado="habilitado",
        ).exclude(pk=obj.pk)
        if otros.filter(aula__iexact=datos.get("aula", "").strip()).exists():
            self.add_error("aula", "El aula ya está ocupada en ese horario.")
        if not obj.es_recuperacion:
            regulares = Inscripcion.objects.filter(
                comision__in=comisiones, fecha_baja__isnull=True,
            ).count()
            if datos.get("capacidad") is not None and datos["capacidad"] < regulares:
                self.add_error("capacidad", "La capacidad no puede ser menor que los alumnos regulares activos.")
            if Turno.objects.filter(
                actividad=actividad, es_recuperacion=False, estado="habilitado",
                comisiones__in=comisiones,
            ).exclude(pk=obj.pk).exists():
                self.add_error("comisiones", "Una comisión ya tiene turno habitual para esta actividad.")
            if otros.filter(
                es_recuperacion=False, comisiones__in=comisiones,
            ).exists():
                self.add_error("hora_inicio", "El horario se superpone con otro turno de estas comisiones.")
        return datos


class FormularioTurno(FormularioAcademico):
    asignarme = forms.BooleanField(
        label="Asignarme este turno",
        required=False,
        initial=True,
        help_text="",
    )
    docente_asignado = forms.ModelChoiceField(
        label="Docente asignado",
        queryset=PerfilUsuario.objects.none(),
        required=False,
        empty_label="Seleccionar una opción",
        help_text="Solo se listan docentes asociados a la cátedra del turno.",
    )
    dia = forms.DateField(
        label="Día de cursada",
        help_text="Elegí la fecha concreta del turno.",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    hora_inicio = forms.TimeField(
        label="Desde",
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "step": "60"}),
    )
    hora_fin = forms.TimeField(
        label="Hasta",
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "step": "60"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        catedra = self._catedra_del_turno()
        limite = catedra.limite_sct_por_defecto if catedra is not None else None
        if catedra is None:
            self.fields["limite_sct"].help_text = (
                "Si lo dejás vacío, se usa el límite por defecto de la cátedra."
            )
        elif limite is None:
            self.fields["limite_sct"].help_text = (
                "La cátedra no tiene un límite por defecto configurado; "
                "si lo dejás vacío, no se aplica límite."
            )
        else:
            self.fields["limite_sct"].help_text = (
                f"Si lo dejás vacío, se usa el límite por defecto de la cátedra: {limite}."
            )
        if es_admin(self.user):
            self.fields.pop("asignarme", None)
            if catedra is not None:
                self.fields["docente_asignado"].queryset = (
                    PerfilUsuario.objects.filter(
                        rol=PerfilUsuario.Rol.DOCENTE,
                        desactivado_en__isnull=True,
                        membresiadocente__catedra=catedra,
                    ).select_related("usuario").distinct().order_by(
                        "usuario__last_name", "usuario__first_name",
                    )
                )
                self.fields["docente_asignado"].label_from_instance = lambda p: (
                    f"{p.usuario.last_name}, {p.usuario.first_name} · {p.correo}"
                )
        else:
            self.fields.pop("docente_asignado", None)

    def _catedra_del_turno(self):
        if self.catedra is not None:
            return self.catedra
        if self.instance.pk:
            return self.instance.actividad.unidad.cursada.catedra
        if self.is_bound:
            valor = self.data.get(self.add_prefix("actividad"))
            if valor:
                try:
                    actividad = Actividad.objects.select_related(
                        "unidad__cursada__catedra",
                    ).get(pk=valor)
                except (Actividad.DoesNotExist, TypeError, ValueError):
                    return None
                return actividad.unidad.cursada.catedra
        return None


def etiqueta(obj):
    if isinstance(obj, Catedra):
        return obj.nombre
    if isinstance(obj, Cursada):
        return f"{obj.catedra.nombre} · {obj.periodo}"
    if isinstance(obj, Comision):
        return f"{etiqueta(obj.cursada)} · Comisión {obj.numero}"
    if isinstance(obj, Unidad):
        return f"{etiqueta(obj.cursada)} · Unidad {obj.numero}"
    if isinstance(obj, Actividad):
        return f"{obj.nombre} · {etiqueta(obj.unidad)}"
    if isinstance(obj, Turno):
        return f"{obj.actividad.nombre} · {obj.inicio:%d/%m %H:%M}"
    return obj.nombre


CAMPOS = {
    "catedras": ["nombre", "codigo", "anticipacion_minutos", "dias_apertura", "limite_sct_por_defecto"],
    "cursadas": ["catedra", "periodo", "fecha_cierre"],
    "comisiones": ["cursada", "numero"],
    "unidades": [
        "cursada", "numero", "fecha_inicio", "fecha_fin",
        "anticipacion_minutos_sct", "dias_anticipacion_visualizacion",
    ],
    "tipos": ["nombre", "descripcion"],
    "actividades": ["unidad", "tipo", "nombre"],
    "turnos": [
        "actividad", "dia", "hora_inicio", "hora_fin", "aula", "capacidad",
        "limite_sct", "comisiones", "asignarme", "docente_asignado",
    ],
}


def formulario(recurso):
    clase_formulario = FormularioTurno if recurso == "turnos" else FormularioAcademico
    return forms.modelform_factory(
        MODELOS[recurso], form=clase_formulario, fields=CAMPOS[recurso],
    )
