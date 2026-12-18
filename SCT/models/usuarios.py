from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class PerfilUsuario(models.Model):
    class Rol(models.TextChoices):
        ALUMNO = "alumno", "Alumno"
        DOCENTE = "docente", "Docente"
        ADMIN = "administrador", "Administrador"

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    rol = models.CharField(max_length=20, choices=Rol)
    legajo = models.CharField(max_length=30, unique=True, null=True, blank=True)
    correo = models.EmailField()
    dni = models.CharField(max_length=20, blank=True, db_index=True)
    desactivado_en = models.DateTimeField(null=True, blank=True)
    eliminado_en = models.DateTimeField(null=True, blank=True)
    email_confirmado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("correo"),
                condition=models.Q(eliminado_en__isnull=True),
                name="sct_correo_activo_unico",
            ),
            models.CheckConstraint(
                condition=~models.Q(rol="alumno") | (
                    models.Q(legajo__isnull=False) & ~models.Q(legajo="")
                ),
                name="sct_alumno_requiere_legajo",
            ),
        ]

    def __str__(self):
        return self.legajo or self.correo


class TokenConfirmacion(models.Model):
    finalidad = models.CharField(max_length=15, default="activacion", choices=[("activacion", "Activación"), ("recuperacion", "Recuperación")])
    perfil = models.ForeignKey(PerfilUsuario, on_delete=models.PROTECT)
    resumen = models.CharField(max_length=64, unique=True)
    correo_destino = models.EmailField()
    vence_en = models.DateTimeField()
    usado_en = models.DateTimeField(null=True, blank=True)
    invalidado_en = models.DateTimeField(null=True, blank=True)


class MembresiaDocente(models.Model):
    docente = models.ForeignKey(PerfilUsuario, on_delete=models.PROTECT)
    catedra = models.ForeignKey("SCT.Catedra", on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["docente", "catedra"], name="sct_membresia_docente_unica")]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.docente_id and self.docente.rol != PerfilUsuario.Rol.DOCENTE:
            raise ValidationError("La membresía requiere un docente.")


class LimiteIntentos(models.Model):
    clave = models.CharField(max_length=64, unique=True)
    inicio = models.DateTimeField()
    cantidad = models.PositiveIntegerField(default=0)
