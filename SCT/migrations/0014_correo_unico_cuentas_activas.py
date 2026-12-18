from django.db import migrations, models
from django.db.models.functions import Lower


class Migration(migrations.Migration):
    dependencies = [("SCT", "0013_perfilusuario_eliminado_en")]

    operations = [
        migrations.RemoveConstraint(
            model_name="perfilusuario",
            name="sct_correo_unico",
        ),
        migrations.AddConstraint(
            model_name="perfilusuario",
            constraint=models.UniqueConstraint(
                Lower("correo"),
                condition=models.Q(eliminado_en__isnull=True),
                name="sct_correo_activo_unico",
            ),
        ),
    ]
