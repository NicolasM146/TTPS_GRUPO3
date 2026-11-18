from django.conf import settings
from django.db import models


class EventoAuditoria(models.Model):
    catedra = models.ForeignKey("SCT.Catedra", on_delete=models.PROTECT, null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    rol_actor = models.CharField(max_length=20, blank=True)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    operacion = models.CharField(max_length=60)
    entidad = models.CharField(max_length=60)
    entidad_id = models.PositiveBigIntegerField(null=True, blank=True)
    antes = models.JSONField(null=True, blank=True)
    despues = models.JSONField(null=True, blank=True)
    justificacion = models.TextField(blank=True)
