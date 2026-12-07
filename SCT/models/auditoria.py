from django.conf import settings
from django.db import models


class AuditoriaQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionError("Los eventos de auditoría no pueden editarse.")

    def delete(self):
        raise PermissionError("Los eventos de auditoría no pueden borrarse.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise PermissionError("Los eventos de auditoría no pueden editarse.")


class EventoAuditoria(models.Model):
    objects = AuditoriaQuerySet.as_manager()

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Los eventos de auditoría no pueden editarse.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Los eventos de auditoría no pueden borrarse.")

    catedra = models.ForeignKey(
        "SCT.Catedra", on_delete=models.DO_NOTHING, db_constraint=False, null=True, blank=True,
    )
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    rol_actor = models.CharField(max_length=20, blank=True)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    operacion = models.CharField(max_length=60)
    entidad = models.CharField(max_length=60)
    entidad_id = models.PositiveBigIntegerField(null=True, blank=True)
    antes = models.JSONField(null=True, blank=True)
    despues = models.JSONField(null=True, blank=True)
    justificacion = models.TextField(blank=True)
