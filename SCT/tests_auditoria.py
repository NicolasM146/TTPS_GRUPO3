from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import Catedra, EventoAuditoria, PerfilUsuario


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
            self.assertEqual(self.client.get(url).status_code, 302)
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

    def test_catalogo_cubre_codigos_de_otros_modulos(self):
        """RF27 describe los códigos que emiten los módulos de usuarios y académico."""
        esperados = {
            'crear_catedra': 'Alta de cátedra',
            'editar_catedra': 'Edición de cátedra',
            'eliminar_catedra': 'Baja de cátedra',
            'RF08.4_reactivacion': 'Reactivación de cuenta',
            'reenvio_activacion': 'Reenvío de activación',
        }
        for operacion in esperados:
            EventoAuditoria.objects.create(
                actor=None, rol_actor='Sistema', operacion=operacion,
                entidad='catedra', entidad_id=1,
            )
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:auditoria'))
        for operacion, etiqueta in esperados.items():
            with self.subTest(operacion=operacion):
                self.assertContains(respuesta, etiqueta)

    def test_acciones_nuevas_tienen_descripcion(self):
        EventoAuditoria.objects.create(
            actor=None, rol_actor='Sistema', operacion='RF12',
            entidad='cambiotransitorio', entidad_id=5,
        )
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:auditoria'), {'operacion': 'RF12'})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        self.assertContains(respuesta, 'Solicitud de cambio transitorio')
        self.assertContains(respuesta, '<td>Cambio transitorio</td>')
        self.assertContains(respuesta, '<strong>ID Entidad:</strong> 5')

    def test_detalle_muestra_campos_cambiados_y_justificacion(self):
        """RF26/RF27: el detalle muestra sólo los campos que cambiaron."""
        catedra = Catedra.objects.create(nombre='Fisiología', codigo='T-AUD')
        EventoAuditoria.objects.create(
            actor=self.admin, rol_actor='administrador', operacion='RF19',
            entidad='cambiotransitorio', entidad_id=7, catedra=catedra,
            antes={'estado': 'activo', 'aula': 'A'}, despues={'estado': 'cancelado_admin', 'aula': 'A'},
            justificacion='Pedido del estudiante',
        )
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:auditoria'))
        self.assertContains(respuesta, 'Ver detalle')
        self.assertContains(respuesta, 'data-detalle="detalle-')
        self.assertContains(respuesta, 'aria-controls="detalle-')
        self.assertContains(respuesta, '<strong>ID Entidad:</strong> 7')
        self.assertContains(respuesta, '<strong>Cátedra:</strong> Fisiología')
        self.assertContains(respuesta, 'Estado anterior')
        self.assertContains(respuesta, 'Estado actual')
        self.assertContains(respuesta, '<strong>estado:</strong> activo')
        self.assertContains(respuesta, '<strong>estado:</strong> cancelado_admin')
        self.assertNotContains(respuesta, '<strong>aula:</strong>')
        self.assertContains(respuesta, 'Justificación')
        self.assertContains(respuesta, 'Pedido del estudiante')

    def test_cambios_sin_diferencias_quedan_vacios(self):
        from SCT.views.auditoria import _cambios
        self.assertEqual(_cambios({'estado': 'activo'}, {'estado': 'activo'}), ([], []))
        self.assertEqual(
            _cambios({'estado': 'activo', 'aula': 'A'}, {'estado': 'cancelado', 'aula': 'A'}),
            (
                [{'campo': 'estado', 'valor': 'activo'}],
                [{'campo': 'estado', 'valor': 'cancelado'}],
            ),
        )

    def test_filtro_de_accion_es_un_select(self):
        """El tipo de acción usa el mismo control nativo que rol y entidad."""
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:auditoria'))
        self.assertContains(respuesta, '<select name="operacion"')
        self.assertNotContains(respuesta, 'data-selector-auditoria')

    def test_paginacion_ofrece_primera_y_ultima(self):
        for indice in range(13):
            EventoAuditoria.objects.create(
                actor=None, rol_actor='Sistema', operacion='RF01',
                entidad='padron', entidad_id=indice,
            )
        self.client.force_login(self.admin)
        url = reverse('SCT:auditoria')
        primera = self.client.get(url)
        self.assertContains(primera, '>Última<')
        self.assertNotContains(primera, '>Primera<')
        ultima = self.client.get(url, {'pagina': 2})
        self.assertContains(ultima, '>Primera<')
        self.assertNotContains(ultima, '>Última<')
