"""Protege la auditoría contra UPDATE/DELETE también en PostgreSQL."""

from django.db import migrations


TRIGGER = "sct_eventoauditoria_inmutable"
FUNCTION = "sct_bloquear_eventoauditoria"


def proteger(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(f"""
        CREATE OR REPLACE FUNCTION {FUNCTION}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION USING
                ERRCODE = 'unique_violation',
                MESSAGE = 'Los eventos de auditoría son inmutables';
        END;
        $$;
    """)
    schema_editor.execute(f"""
        DROP TRIGGER IF EXISTS {TRIGGER} ON "SCT_eventoauditoria";
        CREATE TRIGGER {TRIGGER}
        BEFORE UPDATE OR DELETE ON "SCT_eventoauditoria"
        FOR EACH ROW EXECUTE FUNCTION {FUNCTION}();
    """)


def revertir(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(f'DROP TRIGGER IF EXISTS {TRIGGER} ON "SCT_eventoauditoria";')
    schema_editor.execute(f"DROP FUNCTION IF EXISTS {FUNCTION}();")


class Migration(migrations.Migration):
    dependencies = [("SCT", "0011_alter_actividad_estado_alter_turno_estado")]
    operations = [migrations.RunPython(proteger, revertir)]
