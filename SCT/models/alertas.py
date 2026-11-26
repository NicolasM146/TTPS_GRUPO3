"""Configuración de alertas y registro de solicitudes fallidas (RF25)."""
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class ConfiguracionAlertas(models.Model):
    """Fila única con los umbrales de las alertas del sistema.

    Los umbrales se expresan en plazas libres, no en porcentaje: es lo que el
    administrador puede interpretar sin calcular según la capacidad del aula.
    """

    cupo_fisico_activa = models.BooleanField(default=True)
    cupo_fisico_advertencia = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1)],
        help_text="Plazas libres desde las que se muestra una advertencia.",
    )
    cupo_fisico_critica = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)],
        help_text="Plazas libres desde las que la alerta es crítica.",
    )

    cupo_sct_activa = models.BooleanField(default=True)
    cupo_sct_advertencia = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1)],
        help_text="Lugares disponibles para SCT desde los que se advierte.",
    )
    cupo_sct_critica = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)],
        help_text="Lugares disponibles para SCT desde los que la alerta es crítica.",
    )

    reubicacion_activa = models.BooleanField(default=True)

    intentos_activa = models.BooleanField(default=True)
    intentos_limite = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1)],
        help_text="Cantidad de rechazos que se considera recurrente.",
    )
    intentos_horas = models.PositiveSmallIntegerField(
        default=24, validators=[MinValueValidator(1)],
        help_text="Ventana en horas para contar los rechazos.",
    )

    horizonte_dias = models.PositiveSmallIntegerField(
        default=14, validators=[MinValueValidator(1)],
        help_text="Días hacia adelante que se revisan al buscar turnos con cupo al límite.",
    )

    def __str__(self):
        return "Configuración de alertas"

    def clean(self):
        errores = {}
        if self.cupo_fisico_advertencia < self.cupo_fisico_critica:
            errores["cupo_fisico_advertencia"] = (
                "La advertencia debe ser mayor o igual que el nivel crítico."
            )
        if self.cupo_sct_advertencia < self.cupo_sct_critica:
            errores["cupo_sct_advertencia"] = (
                "La advertencia debe ser mayor o igual que el nivel crítico."
            )
        if errores:
            raise ValidationError(errores)


class IntentoFallidoSCT(models.Model):
    """Solicitud de cambio rechazada, para detectar intentos recurrentes.

    No es un evento de auditoría: RF26 tiene un catálogo cerrado y un rechazo
    no es una operación auditable. Se registra fuera de la transacción que se
    revierte, para que el rollback no lo borre.
    """

    class Motivo(models.TextChoices):
        SIN_CUPO = "sin_cupo", "Sin cupo en el turno destino"
        FUERA_DE_VENTANA = "fuera_de_ventana", "Fuera de la ventana de solicitud"
        TURNO_SUSPENDIDO = "turno_suspendido", "Turno suspendido o cancelado"
        SIN_INSCRIPCION = "sin_inscripcion", "Sin inscripción vigente"
        SCT_ACTIVO = "sct_activo", "Ya tiene un cambio activo"
        TURNO_NO_HABILITADO = "turno_no_habilitado", "Turno no habilitado para SCT"
        OTRO = "otro", "Otro motivo"

    alumno = models.ForeignKey("SCT.PerfilUsuario", on_delete=models.PROTECT)
    actividad = models.ForeignKey("SCT.Actividad", on_delete=models.PROTECT)
    turno_destino = models.ForeignKey(
        "SCT.Turno", on_delete=models.PROTECT, null=True, blank=True,
    )
    catedra = models.ForeignKey("SCT.Catedra", on_delete=models.PROTECT)
    motivo = models.CharField(max_length=30, choices=Motivo)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["alumno", "actividad", "fecha"]),
            models.Index(fields=["fecha"]),
        ]
        verbose_name = "solicitud fallida"
        verbose_name_plural = "solicitudes fallidas"

    def __str__(self):
        return f"{self.alumno} · {self.actividad} · {self.get_motivo_display()}"
