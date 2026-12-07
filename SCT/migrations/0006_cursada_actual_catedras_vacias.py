from django.db import migrations
from django.utils import timezone


def crear_cursadas_actuales(apps, schema_editor):
    Catedra = apps.get_model("SCT", "Catedra")
    Cursada = apps.get_model("SCT", "Cursada")
    periodo = str(timezone.localdate().year)
    for catedra in Catedra.objects.all().iterator():
        if not Cursada.objects.filter(catedra_id=catedra.pk).exists():
            Cursada.objects.create(catedra_id=catedra.pk, periodo=periodo)


class Migration(migrations.Migration):

    dependencies = [
        ("SCT", "0005_comision_numero_positivo"),
    ]

    operations = [
        migrations.RunPython(crear_cursadas_actuales, migrations.RunPython.noop),
    ]
