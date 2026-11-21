"""La carga sintética es repetible y está restringida al entorno de desarrollo."""
from io import StringIO

from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from SCT.management.commands.cargar_datos_prueba import CLAVE_DEMO
from SCT.models import Catedra, Inscripcion, PerfilUsuario, Turno


@override_settings(DEBUG=True)
class DatosPruebaTests(TestCase):
    def test_carga_repetible_con_cuentas_y_cronogramas(self):
        call_command("cargar_datos_prueba", stdout=StringIO())
        totales = (Catedra.objects.count(), PerfilUsuario.objects.count(), Inscripcion.objects.count(), Turno.objects.count())
        self.assertEqual(totales, (3, 127, 363, 90))
        self.assertIsNotNone(authenticate(username="sct_prueba_admin@example.com", password=CLAVE_DEMO))
        self.assertIsNotNone(authenticate(username="25801/6", password=CLAVE_DEMO))
        for identificador in ('admin@example.com', 'docente@example.com', '1234'):
            self.assertIsNotNone(authenticate(username=identificador, password='1234'))
        alumno = PerfilUsuario.objects.get(legajo="25801/6")
        self.assertEqual(alumno.inscripcion_set.filter(fecha_baja__isnull=True).count(), 3)
        call_command("cargar_datos_prueba", stdout=StringIO())
        self.assertEqual(totales, (Catedra.objects.count(), PerfilUsuario.objects.count(), Inscripcion.objects.count(), Turno.objects.count()))

    @override_settings(DEBUG=False)
    def test_prohibido_sin_debug(self):
        with self.assertRaises(CommandError):
            call_command("cargar_datos_prueba", stdout=StringIO())
        self.assertFalse(Catedra.objects.exists())

    def test_colision_no_modifica_usuarios_existentes(self):
        usuario = get_user_model().objects.create_user("sct_prueba_admin", password="clave-existente")
        with self.assertRaises(CommandError):
            call_command("cargar_datos_prueba", stdout=StringIO())
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password("clave-existente"))
        self.assertFalse(Catedra.objects.exists())
