from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class CambioTransitorio(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        EFECTIVO = "efectivo", "Efectivo"
        CANCELADO_ALUMNO = "cancelado_alumno", "Cancelado por el alumno"
        CANCELADO_ADMIN = "cancelado_admin", "Cancelado administrativamente"

    inscripcion = models.ForeignKey("SCT.Inscripcion", on_delete=models.PROTECT)
    actividad = models.ForeignKey("SCT.Actividad", on_delete=models.PROTECT)
    turno_origen = models.ForeignKey("SCT.Turno", on_delete=models.PROTECT, related_name="salidas_sct")
    turno_destino = models.ForeignKey("SCT.Turno", on_delete=models.PROTECT, related_name="entradas_sct")
    estado = models.CharField(max_length=20, choices=Estado, default=Estado.ACTIVO)
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    fecha_cancelacion = models.DateTimeField(null=True, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  null=True, blank=True, related_name="sct_creados")
    cancelado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     null=True, blank=True, related_name="sct_cancelados")
    motivo_cancelacion = models.TextField(blank=True)
    es_excepcional = models.BooleanField(default=False)
    justificacion = models.TextField(blank=True)
    reubicacion_pendiente = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=~models.Q(turno_origen=models.F("turno_destino")),
                                   name="sct_turnos_distintos"),
            models.UniqueConstraint(fields=["inscripcion", "actividad"],
                                    condition=models.Q(estado="activo"),
                                    name="sct_cambio_activo_unico"),
            models.CheckConstraint(
                condition=models.Q(es_excepcional=False) |
                (models.Q(creado_por__isnull=False) & ~models.Q(justificacion="")),
                name="sct_excepcional_con_actor_motivo",
            ),
        ]
        indexes = [
            models.Index(fields=["turno_destino", "estado"]),
            models.Index(fields=["inscripcion", "fecha_solicitud"]),
        ]

    def clean(self):
        for campo in ("turno_origen", "turno_destino"):
            if getattr(self, campo + "_id") and getattr(self, campo).actividad_id != self.actividad_id:
                raise ValidationError({campo: "El turno debe pertenecer a la actividad del cambio."})
        if self.inscripcion_id and self.actividad_id:
            if self.inscripcion.cursada_id != self.actividad.unidad.cursada_id:
                raise ValidationError({"inscripcion": "La inscripción y la actividad deben ser de la misma cursada."})
