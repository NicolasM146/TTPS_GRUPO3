from io import StringIO

from django.contrib.auth import SESSION_KEY, get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from SCT.acceso_demo import BACKEND_DEMO
from SCT.models import Cursada, PerfilUsuario
from SCT.services.academico import CODIGO_HISTOLOGIA_DEMO


@override_settings(
    DEBUG=True,
    SCT_ACCESO_DEMO=True,
    AUTHENTICATION_BACKENDS=["django.contrib.auth.backends.ModelBackend", BACKEND_DEMO],
)
class AccesoDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_demo_academico", con_acceso=True, stdout=StringIO())

    def test_ingresar_salir_y_cambiar_alumno(self):
        cronograma = reverse("SCT:cronograma")
        ingresar = reverse("SCT:ingresar_demo")
        salir = reverse("SCT:salir_demo")
        cliente = Client(enforce_csrf_checks=True)
        self.assertRedirects(cliente.get(cronograma), ingresar)
        csrf = cliente.cookies["csrftoken"].value

        respuesta = cliente.post(ingresar, {"dni": "90000001", "csrfmiddlewaretoken": csrf}, follow=True)
        self.assertContains(respuesta, "Cerrar sesión")
        self.assertNotContains(respuesta, "Sesión de prueba")
        self.assertNotContains(respuesta, "90000001")
        self.assertContains(respuesta, "Tu comisión: <strong>Comisión 1</strong>", html=True)
        self.assertContains(respuesta, "Recuperaciones para tu comisión")
        primero = cliente.session[SESSION_KEY]

        self.assertEqual(cliente.get(salir).status_code, 405)
        self.assertEqual(cliente.post(salir).status_code, 403)
        csrf = cliente.cookies["csrftoken"].value
        self.assertRedirects(cliente.post(salir, {"csrfmiddlewaretoken": csrf}), ingresar)
        self.assertNotIn(SESSION_KEY, cliente.session)
        self.assertRedirects(cliente.get(cronograma), ingresar)

        csrf = cliente.cookies["csrftoken"].value
        respuesta = cliente.post(ingresar, {"dni": "90000002", "csrfmiddlewaretoken": csrf}, follow=True)
        self.assertContains(respuesta, "Cerrar sesión")
        self.assertNotContains(respuesta, "90000002")
        self.assertContains(respuesta, "Tu comisión: <strong>Comisión 2</strong>", html=True)
        self.assertNotContains(respuesta, "Recuperaciones para tu comisión")
        self.assertNotEqual(primero, cliente.session[SESSION_KEY])
        self.assertEqual(cliente.get(reverse("SCT:listado", args=["turnos"])).status_code, 403)

    def test_rechaza_dni_ajeno_y_acceso_no_local(self):
        usuario = get_user_model().objects.create_user("alumno_regular")
        PerfilUsuario.objects.create(
            usuario=usuario, rol=PerfilUsuario.Rol.ALUMNO, legajo="1234/1",
            dni="44444444", correo="regular@example.com",
        )
        url = reverse("SCT:ingresar_demo")
        respuesta = self.client.post(url, {"dni": "44444444"})
        self.assertContains(respuesta, "Ingresá uno de los DNI de prueba disponibles.")
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(self.client.post(url, {"dni": "90000001"}, REMOTE_ADDR="192.0.2.1").status_code, 404)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_materias_y_turnos_se_limitan_a_la_inscripcion_del_alumno(self):
        url = reverse("SCT:cronograma")
        ingresar = reverse("SCT:ingresar_demo")
        histologia = Cursada.objects.get(catedra__codigo=CODIGO_HISTOLOGIA_DEMO)

        self.client.post(ingresar, {"dni": "90000001"})
        fisiologia = self.client.get(url)
        self.assertContains(fisiologia, "Mis materias")
        self.assertContains(fisiologia, 'aria-controls="panel-materias"')
        self.assertContains(fisiologia, "SCT/css/panel-materias.css")
        self.assertContains(fisiologia, "SCT/js/panel-materias.js")
        self.assertContains(fisiologia, "Histología y Embriología")
        self.assertContains(fisiologia, "Trabajo práctico de fisiología")
        self.assertNotContains(fisiologia, "Trabajo práctico de tejidos")

        respuesta = self.client.get(url, {"cursada": histologia.pk, "destino": 4})
        self.assertContains(respuesta, "Trabajo práctico de tejidos")
        self.assertContains(respuesta, "Tu comisión: <strong>Comisión 3</strong>", html=True)
        self.assertNotContains(respuesta, "Trabajo práctico de fisiología")
        self.assertContains(respuesta, '<option value="4" selected>Comisión 4</option>', html=True)
        self.assertContains(respuesta, f'<a href="?cursada={histologia.pk}">Ver todas</a>', html=True)

        self.client.post(reverse("SCT:salir_demo"))
        self.client.post(ingresar, {"dni": "90000002"})
        self.assertNotContains(self.client.get(url), "Histología y Embriología")
        self.assertEqual(self.client.get(url, {"cursada": histologia.pk}).status_code, 404)

    def test_la_sesion_demo_se_invalida_fuera_de_desarrollo(self):
        ingresar = reverse("SCT:ingresar_demo")
        self.assertEqual(self.client.post(ingresar, {"dni": "90000001"}).status_code, 302)
        self.assertIn(SESSION_KEY, self.client.session)
        with override_settings(DEBUG=False):
            self.assertEqual(self.client.get(ingresar).status_code, 404)
            self.assertEqual(self.client.get(reverse("SCT:cronograma")).status_code, 403)
