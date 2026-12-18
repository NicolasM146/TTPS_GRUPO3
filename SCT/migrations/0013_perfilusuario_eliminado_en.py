from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("SCT", "0012_auditoria_postgresql_inmutable")]

    operations = [
        migrations.AddField(
            model_name="perfilusuario",
            name="eliminado_en",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
