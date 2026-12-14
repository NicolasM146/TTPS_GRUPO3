from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from SCT.forms.academico import etiqueta
from SCT.models import (
    AsignacionDocente, Catedra, Comision, MembresiaDocente, PerfilUsuario, TipoActividad, Turno, Unidad,
)
from SCT.services.academico import alcance, alcance_activo, catedras_visibles


class FiltroTurnosForm(forms.Form):
    catedra = forms.ModelChoiceField(
        label="Cátedra", queryset=Catedra.objects.none(), required=False,
        empty_label="Todas las cátedras",
    )
    unidad = forms.ModelChoiceField(
        label="Unidad", queryset=Unidad.objects.none(), required=False,
        empty_label="Todas las unidades",
    )
    tipo = forms.ModelChoiceField(
        label="Tipo de actividad", queryset=TipoActividad.objects.none(), required=False,
        empty_label="Todos los tipos",
    )
    desde = forms.DateField(label="Desde", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catedra"].queryset = (
            catedras_visibles(user)
            .filter(cursada__desactivada_en__isnull=True)
            .distinct()
            .order_by("nombre", "pk")
        )
        self.fields["unidad"].queryset = alcance_activo(user, Unidad).select_related(
            "cursada__catedra").order_by("cursada__catedra__nombre", "numero")
        self.fields["unidad"].label_from_instance = etiqueta
        self.fields["tipo"].queryset = alcance(user, TipoActividad).order_by("nombre")
        self.fields["tipo"].label_from_instance = lambda tipo: tipo.nombre

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            raise ValidationError("La fecha desde debe ser anterior o igual a la fecha hasta.")
        return datos


class SelectorCatedraForm(forms.Form):
    catedra = forms.ModelChoiceField(
        label="Cátedra", queryset=Catedra.objects.none(),
        empty_label="Seleccioná una cátedra",
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catedra"].queryset = (
            catedras_visibles(user)
            .filter(cursada__desactivada_en__isnull=True)
            .distinct()
            .order_by("nombre", "pk")
        )


class SelectConDatos(forms.Select):
    """Select que agrega atributos ``data-*`` a cada opción para filtrarlas en el navegador."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.datos = {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs,
        )
        clave = str(getattr(value, "value", value))
        opcion["attrs"].update(self.datos.get(clave, {}))
        return opcion


class DocenteAsignacionForm(forms.Form):
    """RF22: docente al que se le cargan una o más filas de asignación."""
    docente = forms.ModelChoiceField(label="Docente", queryset=PerfilUsuario.objects.none(),
                                     empty_label="Seleccioná un docente", widget=SelectConDatos)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Cada docente lleva las materias en las que está dado de alta (para filtrar las filas).
        materias = {}
        for docente_id, catedra_id in MembresiaDocente.objects.values_list("docente_id", "catedra_id"):
            materias.setdefault(str(docente_id), []).append(str(catedra_id))
        self.fields["docente"].widget.datos = {
            clave: {"data-catedras": ",".join(ids)} for clave, ids in materias.items()
        }
        self.fields["docente"].queryset = PerfilUsuario.objects.filter(
            rol=PerfilUsuario.Rol.DOCENTE, desactivado_en__isnull=True,
        ).select_related("usuario").order_by("usuario__last_name", "usuario__first_name")
        self.fields["docente"].label_from_instance = lambda p: (
            f"{p.usuario.last_name}, {p.usuario.first_name} · {p.correo}"
        )


class FilaAsignacionForm(forms.Form):
    """Una fila: materia → comisión → unidad (+ modalidad y, si es rotativa, el turno).

    Las reglas de negocio las valida el servicio; acá se comprueba además que lo elegido
    pertenezca a la materia de la fila, aunque el navegador no filtre las opciones.
    """
    catedra = forms.ModelChoiceField(label="Materia", queryset=Catedra.objects.none(),
                                     empty_label="Elegí una materia")
    comision = forms.ModelChoiceField(label="Comisión", queryset=Comision.objects.none(),
                                      empty_label="Elegí una comisión", widget=SelectConDatos)
    unidad = forms.ModelChoiceField(label="Unidad temática", queryset=Unidad.objects.none(),
                                    empty_label="Elegí una unidad", widget=SelectConDatos)
    modalidad = forms.ChoiceField(label="Modalidad", choices=AsignacionDocente.Modalidad.choices,
                                  initial=AsignacionDocente.Modalidad.FIJA)
    turno = forms.ModelChoiceField(
        label="Turno (solo rotativa)", queryset=Turno.objects.none(), required=False,
        empty_label="Elegí un turno", widget=SelectConDatos,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catedra"].queryset = (
            Catedra.objects.filter(cursada__desactivada_en__isnull=True)
            .distinct()
            .order_by("nombre", "pk")
        )

        comisiones = list(Comision.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "numero",
        ))
        self.fields["comision"].queryset = Comision.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "numero",
        )
        self.fields["comision"].label_from_instance = lambda c: f"Comisión {c.numero} · {c.cursada.periodo}"
        self.fields["comision"].widget.datos = {
            str(c.pk): {"data-catedra": c.cursada.catedra_id} for c in comisiones
        }

        unidades = list(Unidad.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "numero",
        ))
        self.fields["unidad"].queryset = Unidad.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "numero",
        )
        self.fields["unidad"].label_from_instance = lambda u: f"Unidad {u.numero} · {u.cursada.periodo}"
        self.fields["unidad"].widget.datos = {
            str(u.pk): {"data-catedra": u.cursada.catedra_id} for u in unidades
        }

        turnos = list(Turno.objects.filter(
            actividad__unidad__cursada__desactivada_en__isnull=True,
        ).select_related(
            "actividad__unidad__cursada",
        ).prefetch_related("comisiones").order_by("-inicio"))
        self.fields["turno"].queryset = Turno.objects.filter(
            actividad__unidad__cursada__desactivada_en__isnull=True,
        ).select_related(
            "actividad__unidad__cursada",
        ).prefetch_related("comisiones").order_by("-inicio")
        self.fields["turno"].label_from_instance = self._etiqueta_turno
        self.fields["turno"].widget.datos = {
            str(t.pk): {
                "data-catedra": t.actividad.unidad.cursada.catedra_id,
                "data-unidad": t.actividad.unidad_id,
                "data-comisiones": ",".join(str(c.pk) for c in t.comisiones.all()),
            } for t in turnos
        }

    @staticmethod
    def _etiqueta_turno(turno):
        numeros = ", ".join(str(n) for n in sorted(c.numero for c in turno.comisiones.all()))
        return (
            f"{turno.actividad.nombre} · {timezone.localtime(turno.inicio):%d/%m/%Y %H:%M} · "
            f"{turno.aula} · Com. {numeros}"
        )

    def clean(self):
        datos = super().clean()
        catedra, comision = datos.get("catedra"), datos.get("comision")
        unidad, turno = datos.get("unidad"), datos.get("turno")
        modalidad = datos.get("modalidad")
        if catedra and comision and comision.cursada.catedra_id != catedra.pk:
            self.add_error("comision", "La comisión no pertenece a la materia elegida.")
        if catedra and unidad and unidad.cursada.catedra_id != catedra.pk:
            self.add_error("unidad", "La unidad no pertenece a la materia elegida.")
        if comision and unidad and comision.cursada_id != unidad.cursada_id:
            self.add_error("unidad", "La unidad y la comisión deben ser de la misma cursada.")
        if modalidad == AsignacionDocente.Modalidad.ROTATIVA and not turno:
            self.add_error("turno", "La asignación rotativa requiere elegir un turno.")
        if modalidad == AsignacionDocente.Modalidad.FIJA and turno:
            self.add_error("turno", "La asignación fija abarca toda la unidad: dejá el turno vacío.")
        if turno:
            if unidad and turno.actividad.unidad_id != unidad.pk:
                self.add_error("turno", "El turno no corresponde a la unidad elegida.")
            if comision and not turno.comisiones.filter(pk=comision.pk).exists():
                self.add_error("turno", "La comisión no está habilitada para ese turno.")
        return datos


FilasAsignacionFormSet = forms.formset_factory(FilaAsignacionForm, extra=0, min_num=1, validate_min=True)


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
        self.fields["turno"].queryset = alcance_activo(actor, Turno).filter(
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
