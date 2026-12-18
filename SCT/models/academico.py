from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from .usuarios import PerfilUsuario


class Catedra(models.Model):
    nombre = models.CharField(max_length=160)
    codigo = models.CharField(max_length=30, unique=True)
    anticipacion_minutos = models.PositiveIntegerField(null=True, blank=True)
    dias_apertura = models.PositiveIntegerField(null=True, blank=True)
    limite_sct_por_defecto = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("nombre"), name="sct_catedra_nombre_unico"),
        ]

    def __str__(self):
        return self.nombre


class Cursada(models.Model):
    def __str__(self):
        return f"{self.catedra} · {self.periodo}"

    catedra = models.ForeignKey(Catedra, on_delete=models.PROTECT)
    periodo = models.CharField(max_length=30)
    fecha_cierre = models.DateField(null=True, blank=True)
    desactivada_en = models.DateTimeField(null=True, blank=True)

    @property
    def esta_activa(self):
        return self.desactivada_en is None

    def cierre_pasado(self, hoy=None):
        """Indica si la fecha de cierre configurada ya quedó atrás."""
        if self.fecha_cierre is None:
            return False
        return (hoy or timezone.localdate()) > self.fecha_cierre

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["catedra", "periodo"], name="sct_cursada_unica"),
        ]


class Comision(models.Model):
    def __str__(self):
        return f"{self.cursada} · Comisión {self.numero}"

    cursada = models.ForeignKey(Cursada, on_delete=models.PROTECT)
    numero = models.PositiveIntegerField(
        validators=[MinValueValidator(1, message="El número de comisión debe ser un entero positivo.")],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cursada", "numero"], name="sct_comision_unica"),
            models.CheckConstraint(
                condition=models.Q(numero__gt=0),
                name="sct_comision_numero_positivo",
            ),
        ]


class Inscripcion(models.Model):
    alumno = models.ForeignKey(PerfilUsuario, on_delete=models.PROTECT)
    cursada = models.ForeignKey(Cursada, on_delete=models.PROTECT)
    comision = models.ForeignKey(Comision, on_delete=models.PROTECT)
    fecha_alta = models.DateTimeField(auto_now_add=True)
    fecha_baja = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["alumno", "cursada"], condition=models.Q(fecha_baja__isnull=True),
                name="sct_inscripcion_activa_unica",
            ),
        ]

    def clean(self):
        if self.alumno_id and self.alumno.rol != PerfilUsuario.Rol.ALUMNO:
            raise ValidationError({"alumno": "La inscripción requiere un alumno."})
        if self.comision_id and self.comision.cursada_id != self.cursada_id:
            raise ValidationError({"comision": "La comisión debe pertenecer a la cátedra."})


class Unidad(models.Model):
    cursada = models.ForeignKey(Cursada, on_delete=models.PROTECT)
    numero = models.PositiveIntegerField()
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    anticipacion_minutos_sct = models.PositiveIntegerField(null=True, blank=True)
    dias_anticipacion_visualizacion = models.PositiveIntegerField(null=True, blank=True)
    # Campos heredados para conservar configuraciones existentes basadas en fecha absoluta.
    apertura_sct = models.DateTimeField(null=True, blank=True)
    cierre_sct = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cursada", "numero"], name="sct_unidad_unica"),
            models.CheckConstraint(condition=models.Q(fecha_fin__gte=models.F("fecha_inicio")),
                                   name="sct_fechas_unidad_validas"),
            models.CheckConstraint(
                condition=models.Q(apertura_sct__isnull=True) | models.Q(cierre_sct__isnull=True)
                | models.Q(cierre_sct__gt=models.F("apertura_sct")),
                name="sct_ventana_unidad_valida",
            ),
        ]


class TipoActividad(models.Model):
    nombre = models.CharField(max_length=40, unique=True)
    descripcion = models.TextField(blank=True)


class EstadoCronograma(models.TextChoices):
    HABILITADO = "habilitado", "Habilitado"
    SUSPENDIDO = "suspendido", "Suspendido"
    CANCELADO = "cancelado", "Cancelado"
    FINALIZADO = "finalizado", "Finalizado"


class Actividad(models.Model):
    unidad = models.ForeignKey(Unidad, on_delete=models.PROTECT)
    tipo = models.ForeignKey(TipoActividad, on_delete=models.PROTECT)
    nombre = models.CharField(max_length=120)
    estado = models.CharField(max_length=12, choices=EstadoCronograma,
                              default=EstadoCronograma.HABILITADO)


class Turno(models.Model):
    actividad = models.ForeignKey(Actividad, on_delete=models.PROTECT)
    inicio = models.DateTimeField()
    fin = models.DateTimeField()
    aula = models.CharField(max_length=100)
    capacidad = models.PositiveIntegerField()
    limite_sct = models.PositiveIntegerField(null=True, blank=True)
    estado = models.CharField(max_length=12, choices=EstadoCronograma,
                              default=EstadoCronograma.HABILITADO)
    es_recuperacion = models.BooleanField(default=False)
    comisiones = models.ManyToManyField(Comision, through="TurnoComision")

    @property
    def estado_visible(self):
        """Estado mostrado al usuario, sin persistir un estado temporal."""
        if self.actividad.estado != EstadoCronograma.HABILITADO:
            return self.actividad.estado
        if self.estado != EstadoCronograma.HABILITADO:
            if self.estado == EstadoCronograma.SUSPENDIDO and self.inicio <= timezone.now():
                return EstadoCronograma.CANCELADO.value
            return self.estado
        if self.inicio <= timezone.now():
            return EstadoCronograma.FINALIZADO.value
        return EstadoCronograma.HABILITADO.value

    @property
    def estado_visible_etiqueta(self):
        return dict(EstadoCronograma.choices)[self.estado_visible]

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(fin__gt=models.F("inicio")),
                                   name="sct_horario_turno_valido"),
        ]


class TurnoComision(models.Model):
    class Vinculo(models.TextChoices):
        HABITUAL = "habitual", "Habitual"
        HABILITADA = "habilitada", "Habilitada para recuperación"

    turno = models.ForeignKey(Turno, on_delete=models.PROTECT)
    comision = models.ForeignKey(Comision, on_delete=models.PROTECT)
    tipo_vinculo = models.CharField(max_length=12, choices=Vinculo)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["turno", "comision"], name="sct_turno_comision_unico"),
        ]

    def clean(self):
        if not (self.turno_id and self.comision_id):
            return
        if self.turno.actividad.unidad.cursada_id != self.comision.cursada_id:
            raise ValidationError({"comision": "La comisión debe pertenecer a la cátedra del turno."})
        if self.turno.es_recuperacion != (self.tipo_vinculo == self.Vinculo.HABILITADA):
            raise ValidationError({"tipo_vinculo": "El vínculo no corresponde al tipo de turno."})


class AsignacionDocente(models.Model):
    class Modalidad(models.TextChoices):
        FIJA = "fija", "Fija"
        ROTATIVA = "rotativa", "Rotativa"

    docente = models.ForeignKey(PerfilUsuario, on_delete=models.PROTECT)
    comision = models.ForeignKey(Comision, on_delete=models.PROTECT)
    unidad = models.ForeignKey(Unidad, on_delete=models.PROTECT)
    turno = models.ForeignKey(Turno, on_delete=models.PROTECT, null=True, blank=True)
    modalidad = models.CharField(max_length=8, choices=Modalidad)

    def clean(self):
        if self.docente_id and self.docente.rol != PerfilUsuario.Rol.DOCENTE:
            raise ValidationError({"docente": "La asignación requiere un docente."})
        if self.comision_id and self.unidad_id and self.comision.cursada_id != self.unidad.cursada_id:
            raise ValidationError({"comision": "La comisión y la unidad deben ser de la misma cátedra."})
        if self.turno_id and self.turno.actividad.unidad_id != self.unidad_id:
            raise ValidationError({"turno": "El turno debe corresponder a la unidad."})
