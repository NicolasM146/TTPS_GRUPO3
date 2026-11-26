from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import EventoAuditoria, PerfilUsuario


class ConsultaAuditoriaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_user('admin_auditoria', password='clave')
        PerfilUsuario.objects.create(usuario=cls.admin, rol='administrador', correo='admin-auditoria@example.com')
        cls.docente = get_user_model().objects.create_user('docente_auditoria', password='clave')
        PerfilUsuario.objects.create(usuario=cls.docente, rol='docente', correo='docente-auditoria@example.com')
        cls.alumno = get_user_model().objects.create_user('alumno_auditoria', password='clave')
        PerfilUsuario.objects.create(usuario=cls.alumno, rol='alumno', legajo='99999/1', correo='alumno-auditoria@example.com')
        EventoAuditoria.objects.create(actor=cls.admin, rol_actor='administrador', operacion='RF01', entidad='padron', entidad_id=1)
        EventoAuditoria.objects.create(actor=None, rol_actor='Sistema', operacion='RF02', entidad='catedra', entidad_id=2)

    def test_permiso_y_solo_lectura(self):
        url = reverse('SCT:auditoria')
        self.assertEqual(self.client.get(url).status_code, 302)
        for usuario in (self.docente, self.alumno):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {}).status_code, 405)
        self.assertEqual(EventoAuditoria.objects.count(), 2)

    def test_filtros_y_fecha_invalida(self):
        self.client.force_login(self.admin)
        url = reverse('SCT:auditoria')
        respuesta = self.client.get(url, {'operacion': 'RF01', 'actor': 'admin_auditoria', 'rol': 'administrador', 'entidad': 'padron', 'desde': timezone.localdate().isoformat()})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        self.assertContains(respuesta, 'Importación de padrón')
        self.assertContains(respuesta, 'tabla-auditoria')
        respuesta = self.client.get(url, {'actor': 'Sistema', 'operacion': 'RF02'})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        respuesta = self.client.get(url, {'desde': (timezone.localdate() + timedelta(days=1)).isoformat()})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 0)
        respuesta = self.client.get(url, {'desde': 'fecha-invalida'})
        self.assertTrue(respuesta.context['formulario'].errors)
        self.assertEqual(respuesta.context['pagina'].paginator.count, 0)

    def test_filtros_por_rol_y_entidad(self):
        self.client.force_login(self.admin)
        url = reverse('SCT:auditoria')
        casos = [
            ({'rol': 'administrador'}, 1),
            ({'rol': 'Sistema'}, 1),
            ({'rol': 'docente'}, 0),
            ({'entidad': 'padron'}, 1),
            ({'entidad': 'catedra'}, 1),
            ({'entidad': 'turno'}, 0),
        ]
        for filtros, esperado in casos:
            with self.subTest(filtros=filtros):
                respuesta = self.client.get(url, filtros)
                self.assertEqual(respuesta.context['pagina'].paginator.count, esperado)

    def test_acciones_nuevas_tienen_descripcion(self):
        EventoAuditoria.objects.create(
            actor=None, rol_actor='Sistema', operacion='RF12',
            entidad='cambiotransitorio', entidad_id=5,
        )
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:auditoria'), {'operacion': 'RF12'})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        self.assertContains(respuesta, 'Solicitud de cambio transitorio')
        self.assertContains(respuesta, 'Cambio transitorio · 5')
