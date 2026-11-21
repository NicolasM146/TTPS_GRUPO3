"""Protección adicional en SQLite, motor actual del proyecto."""
from django.db import migrations


def proteger(apps, schema_editor):
    if schema_editor.connection.vendor == 'sqlite':
        for operacion in ('UPDATE', 'DELETE'):
            schema_editor.execute(
                f'''CREATE TRIGGER sct_auditoria_no_{operacion.lower()}
                BEFORE {operacion} ON "SCT_eventoauditoria"
                BEGIN SELECT RAISE(ABORT, 'La auditoria es inmutable'); END'''
            )


def revertir(apps, schema_editor):
    if schema_editor.connection.vendor == 'sqlite':
        for operacion in ('update', 'delete'):
            schema_editor.execute(f'DROP TRIGGER IF EXISTS sct_auditoria_no_{operacion}')


class Migration(migrations.Migration):
    dependencies = [('SCT', '0002_limiteintentos_perfilusuario_desactivado_en_and_more')]
    operations = [migrations.RunPython(proteger, revertir)]
