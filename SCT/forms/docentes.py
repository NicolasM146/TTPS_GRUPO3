from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from SCT.forms.academico import etiqueta
from SCT.models import (
    Actividad, AsignacionDocente, Catedra, Comision, Cursada, MembresiaDocente,
    PerfilUsuario, TipoActividad, Turno, Unidad,
)
from SCT.services.academico import alcance, alcance_activo, catedras_visibles

SELECCIONAR = "Seleccionar una opción"


class DatosPorOpcion:
    """Agrega atributos ``data-*`` por opción para filtrarlas en el navegador."""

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


class SelectConDatos(DatosPorOpcion, forms.Select):
    """Select con atributos ``data-*`` por opción."""


class CheckboxSelectConDatos(DatosPorOpcion, forms.CheckboxSelectMultiple):
    """Casillas con atributos ``data-*`` por opción; la clase queda solo en el contenedor."""

    def create_option(self, *args, **kwargs):
        opcion = super().create_option(*args, **kwargs)
        opcion["attrs"].pop("class", None)
        return opcion


class FiltroTurnosForm(forms.Form):
    catedra = forms.ModelChoiceField(
        label="Cátedra", queryset=Catedra.objects.none(), required=False,
        empty_label="Todas las cátedras", widget=SelectConDatos,
    )
    unidad = forms.ModelChoiceField(
        label="Unidad", queryset=Unidad.objects.none(), required=False,
        empty_label="Todas las unidades", widget=SelectConDatos,
    )
    tipo = forms.ModelChoiceField(
        label="Tipo de actividad", queryset=TipoActividad.objects.none(), required=False,
        empty_label="Todos los tipos", widget=SelectConDatos,
    )
    desde = forms.DateField(label="Desde", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        catedras = catedras_visibles(user)
        self.fields["catedra"].queryset = (
            catedras
            .filter(cursada__desactivada_en__isnull=True)
            .distinct()
            .order_by("nombre", "pk")
        )
        unidades = alcance_activo(user, Unidad).select_related(
            "cursada__catedra").order_by("cursada__catedra__nombre", "numero")
        self.fields["unidad"].queryset = unidades
        self.fields["unidad"].label_from_instance = etiqueta
        self.fields["unidad"].widget.datos = {
            str(u.pk): {"data-catedra": u.cursada.catedra_id} for u in unidades
        }
        self.fields["tipo"].queryset = alcance(user, TipoActividad).order_by("nombre")
        self.fields["tipo"].label_from_instance = lambda tipo: tipo.nombre

        tipos = {}
        for tipo_id, catedra_id, unidad_id in Actividad.objects.filter(
            unidad__cursada__catedra__in=catedras,
        ).values_list("tipo_id", "unidad__cursada__catedra_id", "unidad_id"):
            datos = tipos.setdefault(tipo_id, {"catedras": set(), "unidades": set()})
            datos["catedras"].add(catedra_id)
            datos["unidades"].add(unidad_id)
        self.fields["tipo"].widget.datos = {
            str(tipo_id): {
                "data-catedras": ",".join(str(x) for x in sorted(datos["catedras"])),
                "data-unidades": ",".join(str(x) for x in sorted(datos["unidades"])),
            } for tipo_id, datos in tipos.items()
        }

        if self.is_bound:
            try:
                catedra_id = int(self.data.get(self.add_prefix("catedra"), ""))
            except (TypeError, ValueError):
                catedra_id = None
            if catedra_id is not None:
                catedra = self.fields["catedra"].queryset.filter(pk=catedra_id).first()
                if catedra is not None:
                    self.fields["unidad"].queryset = self.fields["unidad"].queryset.filter(
                        cursada__catedra=catedra,
                    )

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            raise ValidationError("La fecha desde debe ser anterior o igual a la fecha hasta.")
        return datos


class SelectorCatedraForm(forms.Form):
    cursada = forms.ModelChoiceField(
        label="Cursada", queryset=Cursada.objects.none(),
        required=False, empty_label=SELECCIONAR,
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        catedras = catedras_visibles(user)
        self.fields["cursada"].queryset = Cursada.objects.filter(
            catedra__in=catedras,
            desactivada_en__isnull=True,
        ).select_related("catedra").order_by("catedra__nombre", "-pk")
        self.fields["cursada"].label_from_instance = etiqueta


class DocenteAsignacionForm(forms.Form):
    """RF22: docente al que se le cargan una o más filas de asignación."""
    docente = forms.ModelChoiceField(label="Docente", queryset=PerfilUsuario.objects.none(),
                                     empty_label=SELECCIONAR, widget=SelectConDatos)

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
    """Una fila: cursada → comisiones → unidades (+ modalidad y, si es rotativa, el turno).

    Las reglas de negocio las valida el servicio; acá se comprueba además que lo elegido
    pertenezca a la cursada de la fila, aunque el navegador no filtre las opciones.
    """
    catedra = forms.ModelChoiceField(label="Cursada", queryset=Cursada.objects.none(),
                                     empty_label=SELECCIONAR, widget=SelectConDatos)
    comision = forms.ModelMultipleChoiceField(
        label="Comisiones", queryset=Comision.objects.none(),
        required=False, widget=CheckboxSelectConDatos(attrs={"class": "selector-asignacion"}),
    )
    comision_todas = forms.BooleanField(label="Agregar a todas las comisiones", required=False)
    unidad = forms.ModelMultipleChoiceField(
        label="Unidades temáticas", queryset=Unidad.objects.none(),
        required=False, widget=CheckboxSelectConDatos(attrs={"class": "selector-asignacion"}),
    )
    unidad_todas = forms.BooleanField(label="Agregar a todas las unidades", required=False)
    modalidad = forms.ChoiceField(label="Modalidad", choices=AsignacionDocente.Modalidad.choices,
                                  initial=AsignacionDocente.Modalidad.FIJA)
    turno = forms.ModelChoiceField(
        label="Turno (solo rotativa)", queryset=Turno.objects.none(), required=False,
        empty_label=SELECCIONAR, widget=SelectConDatos,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catedra"].queryset = (
            Cursada.objects.filter(desactivada_en__isnull=True)
            .select_related("catedra")
            .order_by("catedra__nombre", "-periodo", "pk")
        )
        self.fields["catedra"].label_from_instance = lambda c: f"{c.catedra.nombre} · {c.periodo}"
        self.fields["catedra"].widget.datos = {
            str(c.pk): {"data-catedra": c.catedra_id}
            for c in self.fields["catedra"].queryset
        }
        # Compatibilidad con POST antiguos que enviaban el ID de la cátedra.
        if self.is_bound:
            clave = self.add_prefix("catedra")
            valor = self.data.get(clave)
            if valor and not self.fields["catedra"].queryset.filter(pk=valor).exists():
                candidatas = self.fields["catedra"].queryset.filter(catedra_id=valor)
                if candidatas.count() == 1:
                    datos = self.data.copy()
                    datos[clave] = str(candidatas.get().pk)
                    self.data = datos

        comisiones = list(Comision.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "numero",
        ))
        self.fields["comision"].queryset = Comision.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "-cursada__periodo", "numero",
        )
        self.fields["comision"].label_from_instance = lambda c: f"Comisión {c.numero}"
        self.fields["comision"].widget.datos = {
            str(c.pk): {"data-cursada": c.cursada_id} for c in comisiones
        }

        unidades = list(Unidad.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "numero",
        ))
        self.fields["unidad"].queryset = Unidad.objects.filter(
            cursada__desactivada_en__isnull=True,
        ).select_related("cursada").order_by(
            "-cursada__periodo", "numero",
        )
        self.fields["unidad"].label_from_instance = lambda u: f"Unidad {u.numero}"
        self.fields["unidad"].widget.datos = {
            str(u.pk): {"data-cursada": u.cursada_id} for u in unidades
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
                "data-cursada": t.actividad.unidad.cursada_id,
                "data-unidad": t.actividad.unidad_id,
                "data-comisiones": ",".join(str(c.pk) for c in t.comisiones.all()),
            } for t in turnos
        }

    def _valores(self, nombre):
        campo = self.add_prefix(nombre)
        if hasattr(self.data, "getlist"):
            return [v for v in self.data.getlist(campo) if v]
        valor = self.data.get(campo)
        if isinstance(valor, (list, tuple)):
            return [v for v in valor if v]
        return [valor] if valor else []

    def has_changed(self):
        # Las casillas vacías no viajan en el POST: una fila sin datos se considera vacía.
        modalidad = self.data.get(self.add_prefix("modalidad")) or AsignacionDocente.Modalidad.FIJA
        if (
            not self.data.get(self.add_prefix("catedra"))
            and not self._valores("comision")
            and not self._valores("unidad")
            and not self.data.get(self.add_prefix("turno"))
            and modalidad == AsignacionDocente.Modalidad.FIJA
        ):
            return False
        return super().has_changed()

    @staticmethod
    def _etiqueta_turno(turno):
        numeros = ", ".join(str(n) for n in sorted(c.numero for c in turno.comisiones.all()))
        return (
            f"{turno.actividad.nombre} · {timezone.localtime(turno.inicio):%d/%m/%Y %H:%M} · "
            f"{turno.aula} · Com. {numeros}"
        )

    def clean(self):
        datos = super().clean()
        cursada, turno = datos.get("catedra"), datos.get("turno")
        modalidad = datos.get("modalidad")
        comisiones = list(datos.get("comision") or [])
        unidades = list(datos.get("unidad") or [])
        if cursada:
            if datos.get("comision_todas"):
                comisiones = list(self.fields["comision"].queryset.filter(cursada=cursada))
                datos["comision"] = comisiones
            if datos.get("unidad_todas"):
                unidades = list(self.fields["unidad"].queryset.filter(cursada=cursada))
                datos["unidad"] = unidades
        if cursada and any(c.cursada_id != cursada.pk for c in comisiones):
            self.add_error("comision", "La comisión no pertenece a la cursada elegida.")
        if cursada and any(u.cursada_id != cursada.pk for u in unidades):
            self.add_error("unidad", "La unidad no pertenece a la cursada elegida.")
        if cursada and not comisiones:
            self.add_error("comision", "Seleccioná al menos una comisión o agregá todas.")
        if cursada and not unidades:
            self.add_error("unidad", "Seleccioná al menos una unidad o agregá todas.")
        cursadas = {c.cursada_id for c in comisiones} | {u.cursada_id for u in unidades}
        if len(cursadas) > 1:
            self.add_error("unidad", "La unidad y la comisión deben ser de la misma cursada.")
        if modalidad == AsignacionDocente.Modalidad.ROTATIVA:
            if not turno:
                self.add_error("turno", "La asignación rotativa requiere elegir un turno.")
            if len(unidades) != 1:
                self.add_error("unidad", "La asignación rotativa corresponde a una sola unidad.")
        if modalidad == AsignacionDocente.Modalidad.FIJA and turno:
            self.add_error("turno", "La asignación fija abarca toda la unidad: dejá el turno vacío.")
        if turno:
            if len(unidades) == 1 and turno.actividad.unidad_id != unidades[0].pk:
                self.add_error("turno", "El turno no corresponde a la unidad elegida.")
            if comisiones:
                habilitadas = set(turno.comisiones.values_list("pk", flat=True))
                if any(c.pk not in habilitadas for c in comisiones):
                    self.add_error("turno", "La comisión no está habilitada para ese turno.")
        return datos


FilasAsignacionFormSet = forms.formset_factory(FilaAsignacionForm, extra=0, min_num=1, validate_min=True)


class MotivoForm(forms.Form):
    motivo = forms.CharField(label="Motivo", max_length=1000,
                             widget=forms.Textarea(attrs={"rows": 3}))


class SuspensionForm(MotivoForm):
    """RF10: el turno o la actividad pasa a Suspendido."""
    estado = forms.CharField(initial="suspendido", required=False, widget=forms.HiddenInput())

    def clean_estado(self):
        estado = self.cleaned_data.get("estado") or "suspendido"
        if estado != "suspendido":
            raise ValidationError("La única suspensión disponible es Suspendido.")
        return estado


class ExcepcionalForm(forms.Form):
    """RF20: cambio forzado con sobrecupo. La justificación es obligatoria."""
    legajo = forms.CharField(
        label="Estudiante seleccionado", max_length=30, widget=forms.HiddenInput,
    )
    cursada = forms.ModelChoiceField(
        label="Cursada", queryset=Cursada.objects.none(), required=False,
        empty_label="Todas las cursadas", widget=SelectConDatos,
    )
    unidad = forms.ModelChoiceField(
        label="Unidad", queryset=Unidad.objects.none(), required=False,
        empty_label="Todas las unidades", widget=SelectConDatos,
    )
    fecha = forms.DateField(
        label="Fecha", required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    turno = forms.ModelChoiceField(
        label="Turno de destino", queryset=Turno.objects.none(),
        empty_label=SELECCIONAR, widget=SelectConDatos,
    )
    justificacion = forms.CharField(label="Justificación", max_length=1000,
                                    widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        cursadas = alcance_activo(actor, Cursada).select_related(
            "catedra",
        ).order_by("catedra__nombre", "-periodo", "pk")
        unidades = alcance_activo(actor, Unidad).select_related(
            "cursada__catedra",
        ).order_by("cursada__catedra__nombre", "-cursada__periodo", "numero", "pk")
        turnos = alcance_activo(actor, Turno).filter(
            estado="habilitado", actividad__estado="habilitado", inicio__gt=timezone.now(),
        ).select_related(
            "actividad__unidad__cursada__catedra", "actividad__unidad",
        ).prefetch_related("turnocomision_set__comision").order_by("inicio", "pk")
        self.fields["cursada"].queryset = cursadas
        self.fields["cursada"].label_from_instance = etiqueta
        self.fields["cursada"].widget.datos = {
            str(cursada.pk): {"data-cursada": cursada.pk} for cursada in cursadas
        }

        valores = self.data if self.is_bound else self.initial

        def seleccionado(nombre, queryset):
            try:
                pk = int(valores.get(self.add_prefix(nombre), ""))
            except (TypeError, ValueError):
                return None
            return queryset.filter(pk=pk).first()

        cursada = seleccionado("cursada", cursadas)
        if cursada is not None:
            unidades = unidades.filter(cursada=cursada)
            turnos = turnos.filter(actividad__unidad__cursada=cursada)
        self.fields["unidad"].queryset = unidades
        self.fields["unidad"].label_from_instance = etiqueta
        self.fields["unidad"].widget.datos = {
            str(unidad.pk): {"data-cursada": unidad.cursada_id} for unidad in unidades
        }
        unidad = seleccionado("unidad", unidades)
        if unidad is not None:
            turnos = turnos.filter(actividad__unidad=unidad)

        try:
            fecha = self.fields["fecha"].clean(valores.get(self.add_prefix("fecha"), ""))
        except ValidationError:
            fecha = None
        if fecha is not None:
            turnos = turnos.filter(inicio__date=fecha)

        self.fields["turno"].queryset = turnos
        self.fields["turno"].label_from_instance = self._etiqueta_turno
        self.fields["turno"].widget.datos = {
            str(turno.pk): {
                "data-cursada": turno.actividad.unidad.cursada_id,
                "data-unidad": turno.actividad.unidad_id,
                "data-fecha": timezone.localtime(turno.inicio).date().isoformat(),
            } for turno in turnos
        }

    @staticmethod
    def _etiqueta_turno(turno):
        comisiones = ", ".join(
            str(n) for n in sorted(v.comision.numero for v in turno.turnocomision_set.all())
        )
        return (
            f"{etiqueta(turno.actividad.unidad.cursada)} · Unidad {turno.actividad.unidad.numero} · "
            f"{turno.actividad.nombre} · "
            f"{timezone.localtime(turno.inicio):%d/%m %H:%M} · {turno.aula} · Com. {comisiones}"
        )

    def clean(self):
        datos = super().clean()
        cursada, unidad, fecha, turno = (
            datos.get("cursada"), datos.get("unidad"), datos.get("fecha"), datos.get("turno"),
        )
        if cursada and unidad and unidad.cursada_id != cursada.pk:
            self.add_error("unidad", "La unidad no pertenece a la cursada elegida.")
        if turno and cursada and turno.actividad.unidad.cursada_id != cursada.pk:
            self.add_error("turno", "El turno no pertenece a la cursada elegida.")
        if turno and unidad and turno.actividad.unidad_id != unidad.pk:
            self.add_error("turno", "El turno no pertenece a la unidad elegida.")
        if turno and fecha and timezone.localtime(turno.inicio).date() != fecha:
            self.add_error("turno", "El turno no corresponde a la fecha elegida.")
        return datos
