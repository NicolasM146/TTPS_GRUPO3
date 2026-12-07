"""Pruebas del panel de estadísticas de uso del sistema (RF24)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Actividad, CambioTransitorio, Catedra, Comision, Cursada, Inscripcion,
    PerfilUsuario, TipoActividad, Turno, TurnoComision, Unidad,
)
from SCT.services import estadisticas as servicio


def crear_perfil(username, rol, nombre='Nombre', apellido='Apellido', legajo=None):
    usuario = get_user_model().objects.create_user(
        username=username, password='Clave-de-prueba-1', first_name=nombre,
        last_name=apellido, email=f'{username}@example.com',
    )
    return PerfilUsuario.objects.create(
        usuario=usuario, rol=rol, legajo=legajo, correo=f'{username}@example.com',
        email_confirmado_en=timezone.now(),
    )


class EstadisticasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = crear_perfil('admin_est', 'administrador', 'Ada', 'Admin')
        cls.docente = crear_perfil('doc_est', 'docente', 'Dora', 'Docente')
        cls.alumno = crear_perfil('alumno_est', 'alumno', 'Ana', 'Alfa', '92001/1')
        cls.companero = crear_perfil('alumno_est2', 'alumno', 'Beto', 'Beta', '92002/1')

        cls.catedra = Catedra.objects.create(nombre='Fisiología', codigo='T-EST')
        cls.cursada = Cursada.objects.create(catedra=cls.catedra, periodo='2026')
        comision = Comision.objects.create(cursada=cls.cursada, numero=1)
        otra_cursada = Cursada.objects.create(
            catedra=Catedra.objects.create(nombre='Histología', codigo='T-EST2'), periodo='2026',
        )
        cls.otra_cursada = otra_cursada

        hoy = timezone.localdate()
        unidad = Unidad.objects.create(
            cursada=cls.cursada, numero=1, fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=60),
        )
        unidad_pasada = Unidad.objects.create(
            cursada=cls.cursada, numero=0, fecha_inicio=hoy - timedelta(days=60), fecha_fin=hoy - timedelta(days=30),
        )
        tipo = TipoActividad.objects.create(nombre='TP-EST')
        cls.actividad = Actividad.objects.create(unidad=unidad, tipo=tipo, nombre='TP de estadísticas')
        actividad_pasada = Actividad.objects.create(
            unidad=unidad_pasada, tipo=tipo, nombre='TP pasado',
        )

        ahora = timezone.now()
        cls.turno_origen = Turno.objects.create(
            actividad=cls.actividad, inicio=ahora + timedelta(days=4),
            fin=ahora + timedelta(days=4, hours=2), aula='Aula O', capacidad=30,
        )
        cls.turno_futuro = Turno.objects.create(
            actividad=cls.actividad, inicio=ahora + timedelta(days=5),
            fin=ahora + timedelta(days=5, hours=2), aula='Aula F', capacidad=30,
        )
        turno_pasado_origen = Turno.objects.create(
            actividad=actividad_pasada, inicio=ahora - timedelta(days=26),
            fin=ahora - timedelta(days=26) + timedelta(hours=2), aula='Aula PO', capacidad=30,
        )
        turno_pasado = Turno.objects.create(
            actividad=actividad_pasada, inicio=ahora - timedelta(days=25),
            fin=ahora - timedelta(days=25) + timedelta(hours=2), aula='Aula P', capacidad=30,
        )
        for turno in (cls.turno_origen, cls.turno_futuro, turno_pasado_origen, turno_pasado):
            TurnoComision.objects.create(turno=turno, comision=comision, tipo_vinculo='habitual')

        inscripcion = Inscripcion.objects.create(
            alumno=cls.alumno, cursada=cls.cursada, comision=comision,
        )
        inscripcion_companero = Inscripcion.objects.create(
            alumno=cls.companero, cursada=cls.cursada, comision=comision,
        )

        def crear(insc, actividad, turno_destino, estado, origen=None):
            return CambioTransitorio.objects.create(
                inscripcion=insc, actividad=actividad, turno_origen=origen or cls.turno_origen,
                turno_destino=turno_destino, estado=estado,
            )

        cls.activo = crear(inscripcion, cls.actividad, cls.turno_futuro, 'activo')
        crear(inscripcion, cls.actividad, cls.turno_futuro, 'efectivo')
        cls.cancelado_alumno = crear(
            inscripcion, cls.actividad, cls.turno_futuro, 'cancelado_alumno',
        )
        crear(inscripcion_companero, cls.actividad, cls.turno_futuro, 'cancelado_admin')
        crear(
            inscripcion_companero, actividad_pasada, turno_pasado, 'activo',
            origen=turno_pasado_origen,
        )

        CambioTransitorio.objects.filter(pk=cls.cancelado_alumno.pk).update(
            fecha_solicitud=ahora - timedelta(days=40),
        )

    def test_resumen_calcula_las_metricas_de_rf24(self):
        totales = servicio.resumen()
        self.assertEqual(totales['solicitados'], 5)
        self.assertEqual(totales['activos'], 1)
        self.assertEqual(totales['efectivos_registrados'], 1)
        self.assertEqual(totales['cancelados_alumno'], 1)
        self.assertEqual(totales['cancelados_admin'], 1)
        self.assertEqual(totales['cancelados'], 2)
        self.assertEqual(totales['efectivos'], 1)
        self.assertEqual(totales['activos_vencidos'], 1)
        self.assertEqual(totales['con_turno_realizado'], 1)

    def test_resumen_filtra_por_fecha_de_solicitud(self):
        desde = timezone.localdate() - timedelta(days=30)
        totales = servicio.resumen(desde=desde)
        self.assertEqual(totales['solicitados'], 4)
        self.assertEqual(totales['cancelados_alumno'], 0)
        self.assertEqual(totales['efectivos'], 1)

    def test_resumen_filtra_por_cursada(self):
        self.assertEqual(servicio.resumen(cursada=self.cursada)['solicitados'], 5)
        self.assertEqual(servicio.resumen(cursada=self.otra_cursada)['solicitados'], 0)

    def test_por_cursada_agrupa_y_calcula_efectivos(self):
        filas = servicio.por_cursada()
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]['inscripcion__cursada__catedra__nombre'], 'Fisiología')
        self.assertEqual(filas[0]['inscripcion__cursada__periodo'], '2026')
        self.assertEqual(filas[0]['etiqueta'], 'Fisiología · 2026')
        self.assertEqual(filas[0]['solicitados'], 5)
        self.assertEqual(filas[0]['efectivos'], 1)

    def test_un_sct_con_turno_futuro_no_cuenta_como_efectivo(self):
        """Un SCT activo cuya clase todavía no ocurrió no es efectivo (D33)."""
        self.assertGreater(self.turno_futuro.fin, timezone.now())
        totales = servicio.resumen()
        self.assertEqual(totales['activos'], 1)
        self.assertEqual(totales['efectivos'], 1)  # solo el activo con turno pasado
        self.assertEqual(totales['con_turno_realizado'], 1)

        Turno.objects.filter(pk=self.turno_futuro.pk).update(
            inicio=timezone.now() - timedelta(days=2),
            fin=timezone.now() - timedelta(days=1),
        )
        totales = servicio.resumen()
        # Ahora vencen el activo y el marcado como efectivo; los cancelados no suman.
        self.assertEqual(totales['activos'], 0)
        self.assertEqual(totales['efectivos'], 3)
        self.assertEqual(totales['cancelados'], 2)
        self.assertEqual(servicio.por_cursada()[0]['efectivos'], 3)

    def test_el_estado_efectivo_tambien_comprueba_la_fecha(self):
        """Aunque el estado diga efectivo, un turno futuro no se cuenta (D33)."""
        CambioTransitorio.objects.filter(pk=self.activo.pk).update(estado='efectivo')
        totales = servicio.resumen()
        self.assertEqual(totales['efectivos_registrados'], 2)
        self.assertEqual(totales['efectivos'], 1)

    def test_panel_requiere_administracion(self):
        url = reverse('SCT:estadisticas')
        for perfil in (self.alumno, self.docente):
            self.client.force_login(perfil.usuario)
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.admin.usuario)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_panel_muestra_metricas_y_estado_derivado(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:estadisticas'))
        self.assertContains(respuesta, 'SCT efectivos')
        self.assertContains(respuesta, 'turno ya se realizó')
        self.assertContains(respuesta, 'Detalle por cátedra y período')
        self.assertContains(respuesta, 'Con turno ya realizado')
        self.assertNotContains(respuesta, 'marcarlos como efectivos')

    def test_rango_invalido_no_muestra_metricas(self):
        """3.1: un rango desde > hasta no debe mostrar totales de todo el período."""
        self.client.force_login(self.admin.usuario)
        hoy = timezone.localdate()
        respuesta = self.client.get(reverse('SCT:estadisticas'), {
            'desde': hoy.isoformat(),
            'hasta': (hoy - timedelta(days=1)).isoformat(),
        })
        self.assertTrue(respuesta.context['formulario'].errors)
        self.assertEqual(respuesta.context['totales']['solicitados'], 0)
        self.assertEqual(respuesta.context['totales']['efectivos'], 0)
        self.assertEqual(respuesta.context['filas'], [])
        self.assertContains(respuesta, 'No hay cambios transitorios para los filtros seleccionados.')

    def test_navegacion_agrupa_auditoria_estadisticas_y_alertas_en_monitoreo(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:estadisticas'))
        self.assertContains(respuesta, '>Monitoreo <span')
        self.assertContains(respuesta, 'Auditoría')
        self.assertContains(respuesta, 'Estadísticas')
        self.assertContains(respuesta, 'Alertas')
        self.assertContains(respuesta, 'aria-current="page"')

    def test_panel_usa_la_leyenda_de_tabla_del_modulo(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:estadisticas'))
        self.assertContains(respuesta, 'tabla-con-leyenda')
        self.assertContains(respuesta, 'Métricas del período seleccionado')
