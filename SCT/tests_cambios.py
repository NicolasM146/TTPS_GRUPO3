"""Pruebas del motor de SCT del estudiante: RF12, RF13 y RF14."""
from datetime import timedelta

from django.contrib.messages import get_messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Actividad, CambioTransitorio, Catedra, Comision, Cursada, EventoAuditoria,
    IntentoFallidoSCT, Inscripcion, TipoActividad, Turno, Unidad,
)
from SCT.services import cambios as motor
from SCT.services import docentes as doc
from SCT.services.academico import cupos
from SCT.tests_docentes import BaseDocentes, crear_perfil, crear_sct, crear_turno


class BaseCambios(BaseDocentes):
    """Escenario de BaseDocentes con la política de la cátedra configurada."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Catedra.objects.filter(pk=cls.catedra.pk).update(
            anticipacion_minutos=60, dias_apertura=7, limite_sct_por_defecto=5,
        )

    def solicitar(self, alumno=None, turno=None):
        return motor.solicitar_sct((alumno or self.al1).usuario, (turno or self.turno_b).pk)

    def intentos(self):
        return list(IntentoFallidoSCT.objects.values_list("motivo", flat=True))

    def turno_pasado(self):
        return crear_turno(self.actividad, timezone.now() - timedelta(days=2), "Aula P", [self.com2])


# ---------------------------------------------------------------- RF12
class SolicitudTests(BaseCambios):
    def test_solicitud_exitosa(self):
        _, antes = cupos(self.turno_b)
        cambio = self.solicitar()
        self.assertEqual(cambio.estado, "activo")
        self.assertEqual(cambio.turno_origen, self.turno_a)
        self.assertEqual(cambio.turno_destino, self.turno_b)
        self.assertEqual(cambio.inscripcion, self.ins1)
        self.assertFalse(cambio.es_excepcional)
        self.assertEqual(cupos(self.turno_b)[1], antes - 1)
        evento = EventoAuditoria.objects.get(operacion="RF12")
        self.assertEqual(evento.actor, self.al1.usuario)
        self.assertEqual(evento.entidad_id, cambio.pk)
        self.assertEqual(evento.catedra, self.catedra)
        self.assertEqual(self.intentos(), [])

    def test_el_alumno_pasa_de_un_listado_al_otro(self):
        self.solicitar()
        regulares_a, _ = doc.esperados(self.turno_a)
        _, externos_b = doc.esperados(self.turno_b)
        self.assertNotIn("90001/1", {i.alumno.legajo for i in regulares_a})
        self.assertIn("90001/1", {i.alumno.legajo for i in externos_b})

    def test_solo_estudiantes(self):
        for actor in (self.doc1, self.admin):
            with self.subTest(rol=actor.rol), self.assertRaises(PermissionDenied):
                motor.solicitar_sct(actor.usuario, self.turno_b.pk)

    def test_turno_inexistente(self):
        with self.assertRaises(Turno.DoesNotExist):
            motor.solicitar_sct(self.al1.usuario, 99999)

    def test_turno_de_otra_catedra_no_existe_para_el_estudiante(self):
        otra = Catedra.objects.create(nombre="Histología", codigo="T-HIS")
        cursada = Cursada.objects.create(catedra=otra, periodo="2026")
        comision = Comision.objects.create(cursada=cursada, numero=1)
        hoy = timezone.localdate()
        unidad = Unidad.objects.create(cursada=cursada, numero=1, fecha_inicio=hoy,
                                       fecha_fin=hoy + timedelta(days=30))
        actividad = Actividad.objects.create(unidad=unidad, tipo=TipoActividad.objects.get(),
                                             nombre="TP otra cátedra")
        turno = crear_turno(actividad, self.inicio, "Aula H", [comision])
        with self.assertRaises(Turno.DoesNotExist):
            motor.solicitar_sct(self.al1.usuario, turno.pk)
        self.assertEqual(self.intentos(), [])

    def test_inscripcion_dada_de_baja(self):
        Inscripcion.objects.filter(pk=self.ins1.pk).update(fecha_baja=timezone.now())
        with self.assertRaises(Turno.DoesNotExist):
            self.solicitar()

    def test_unidad_no_liberada_no_existe_para_el_estudiante(self):
        hoy = timezone.localdate()
        unidad2 = Unidad.objects.create(cursada=self.cursada, numero=2,
                                        fecha_inicio=hoy + timedelta(days=31),
                                        fecha_fin=hoy + timedelta(days=45))
        actividad2 = Actividad.objects.create(unidad=unidad2, tipo=self.actividad.tipo, nombre="TP 2")
        turno = crear_turno(actividad2, self.inicio + timedelta(days=32), "Aula 2", [self.com2])
        crear_turno(actividad2, self.inicio + timedelta(days=32), "Aula 3", [self.com1])
        with self.assertRaises(Turno.DoesNotExist):
            motor.solicitar_sct(self.al1.usuario, turno.pk)

    def test_recuperacion_solo_para_comisiones_habilitadas(self):
        recuperacion = crear_turno(self.actividad, self.inicio + timedelta(days=1),
                                   "Aula R", [self.com2], recuperacion=True)
        with self.assertRaises(Turno.DoesNotExist):
            self.solicitar(alumno=self.al1, turno=recuperacion)
        cambio = self.solicitar(alumno=self.al3, turno=recuperacion)
        self.assertEqual(cambio.turno_origen, self.turno_b)

    def test_turno_habitual_se_rechaza_y_se_registra(self):
        with self.assertRaises(ValidationError):
            self.solicitar(turno=self.turno_a)
        self.assertEqual(self.intentos(), ["turno_no_habilitado"])
        self.assertFalse(CambioTransitorio.objects.exists())

    def test_turno_suspendido(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(estado="suspendido")
        with self.assertRaises(ValidationError):
            self.solicitar()
        self.assertEqual(self.intentos(), ["turno_suspendido"])

    def test_actividad_suspendida(self):
        Actividad.objects.filter(pk=self.actividad.pk).update(estado="suspendido")
        with self.assertRaises(ValidationError):
            self.solicitar()
        self.assertEqual(self.intentos(), ["turno_suspendido"])

    def test_sin_cupo_fisico(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(capacidad=1)
        with self.assertRaisesMessage(ValidationError, "cupos"):
            self.solicitar()
        self.assertEqual(self.intentos(), ["sin_cupo"])

    def test_sin_cupo_por_limite_de_sct(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(limite_sct=0)
        with self.assertRaises(ValidationError):
            self.solicitar()
        self.assertEqual(self.intentos(), ["sin_cupo"])

    def test_el_ultimo_lugar_lo_obtiene_uno_solo(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(capacidad=2)
        self.solicitar(alumno=self.al1)
        with self.assertRaises(ValidationError):
            self.solicitar(alumno=self.al2)
        self.assertEqual(CambioTransitorio.objects.filter(estado="activo").count(), 1)
        self.assertEqual(self.intentos(), ["sin_cupo"])

    def test_fuera_de_ventana_por_anticipacion(self):
        Catedra.objects.filter(pk=self.catedra.pk).update(anticipacion_minutos=60 * 24 * 10)
        with self.assertRaises(ValidationError):
            self.solicitar()
        self.assertEqual(self.intentos(), ["fuera_de_ventana"])

    def test_fuera_de_ventana_porque_todavia_no_abrio(self):
        hoy = timezone.localdate()
        Unidad.objects.filter(pk=self.unidad.pk).update(
            fecha_inicio=hoy + timedelta(days=5), fecha_fin=hoy + timedelta(days=35),
        )
        Catedra.objects.filter(pk=self.catedra.pk).update(dias_apertura=1)
        with self.assertRaises(ValidationError):
            self.solicitar()
        self.assertEqual(self.intentos(), ["fuera_de_ventana"])

    def test_la_unidad_puede_cerrar_antes(self):
        Unidad.objects.filter(pk=self.unidad.pk).update(cierre_sct=timezone.now() - timedelta(hours=1))
        with self.assertRaises(ValidationError):
            self.solicitar()

    def test_politica_sin_configurar(self):
        Catedra.objects.filter(pk=self.catedra.pk).update(anticipacion_minutos=None)
        with self.assertRaisesMessage(ValidationError, "política"):
            self.solicitar()
        self.assertEqual(self.intentos(), ["fuera_de_ventana"])

    def test_turno_ya_pasado(self):
        with self.assertRaises(ValidationError):
            self.solicitar(turno=self.turno_pasado())

    def test_un_solo_cambio_activo_por_actividad(self):
        self.solicitar()
        with self.assertRaises(ValidationError):
            self.solicitar()
        self.assertEqual(CambioTransitorio.objects.count(), 1)
        self.assertEqual(self.intentos(), ["sct_activo"])

    def test_los_intentos_quedan_aunque_la_transaccion_se_revierta(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(capacidad=1)
        for _ in range(3):
            with self.assertRaises(ValidationError):
                self.solicitar()
        self.assertEqual(IntentoFallidoSCT.objects.filter(alumno=self.al1).count(), 3)


# ---------------------------------------------------------------- RF13
class CancelacionPropiaTests(BaseCambios):
    def test_cancelacion_exitosa(self):
        cambio = self.solicitar()
        motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "cancelado_alumno")
        self.assertEqual(cambio.cancelado_por, self.al1.usuario)
        self.assertIsNotNone(cambio.fecha_cancelacion)
        self.assertFalse(cambio.reubicacion_pendiente)
        evento = EventoAuditoria.objects.get(operacion="RF13")
        self.assertEqual(evento.actor, self.al1.usuario)
        regulares_a, _ = doc.esperados(self.turno_a)
        _, externos_b = doc.esperados(self.turno_b)
        self.assertIn("90001/1", {i.alumno.legajo for i in regulares_a})
        self.assertEqual(externos_b, [])

    def test_sin_lugar_en_el_origen_no_se_cancela(self):
        cambio = self.solicitar()
        Turno.objects.filter(pk=self.turno_a.pk).update(capacidad=1)
        with self.assertRaisesMessage(ValidationError, "vacantes"):
            motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")
        self.assertFalse(EventoAuditoria.objects.filter(operacion="RF13").exists())

    def test_origen_suspendido(self):
        cambio = self.solicitar()
        Turno.objects.filter(pk=self.turno_a.pk).update(estado="suspendido")
        with self.assertRaisesMessage(ValidationError, "suspendido"):
            motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)

    def test_fuera_de_plazo(self):
        cambio = self.solicitar()
        Catedra.objects.filter(pk=self.catedra.pk).update(anticipacion_minutos=60 * 24 * 10)
        with self.assertRaisesMessage(ValidationError, "plazo"):
            motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_limite_de_cancelacion_puede_sobrescribirse_por_unidad(self):
        cambio = self.solicitar()
        Unidad.objects.filter(pk=self.unidad.pk).update(anticipacion_minutos_sct=60 * 24 * 10)

        with self.assertRaisesMessage(ValidationError, "plazo"):
            motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)

        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_ya_cancelado(self):
        cambio = self.solicitar()
        motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)
        with self.assertRaises(ValidationError):
            motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)

    def test_cancelado_por_la_catedra_no_se_puede_cancelar_de_nuevo(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b, estado="cancelado_admin")
        with self.assertRaises(ValidationError):
            motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)

    def test_no_se_puede_cancelar_el_de_otro(self):
        cambio = self.solicitar()
        with self.assertRaises(CambioTransitorio.DoesNotExist):
            motor.cancelar_sct_propio(self.al2.usuario, cambio.pk)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_solo_estudiantes(self):
        cambio = self.solicitar()
        with self.assertRaises(PermissionDenied):
            motor.cancelar_sct_propio(self.doc1.usuario, cambio.pk)

    def test_puede_volver_a_solicitar_despues_de_cancelar(self):
        cambio = self.solicitar()
        motor.cancelar_sct_propio(self.al1.usuario, cambio.pk)
        nuevo = self.solicitar()
        self.assertNotEqual(nuevo.pk, cambio.pk)


# ---------------------------------------------------------------- RF14
class ConsultaTests(BaseCambios):
    def test_activos_e_historial(self):
        activo = self.solicitar()
        cancelado = crear_sct(self.ins1, self.turno_a, self.turno_b,
                              estado="cancelado_alumno", fecha_cancelacion=timezone.now())
        activos, historial = motor.mis_cambios(self.al1.usuario)
        self.assertEqual([c.pk for c in activos], [activo.pk])
        self.assertEqual([c.pk for c in historial], [cancelado.pk])

    def test_un_cambio_cuyo_turno_ya_termino_figura_como_efectivo(self):
        pasado = self.turno_pasado()
        cambio = crear_sct(self.ins1, self.turno_a, pasado)
        activos, historial = motor.mis_cambios(self.al1.usuario)
        self.assertEqual(list(activos), [])
        self.assertEqual([c.pk for c in historial], [cambio.pk])
        self.assertEqual(motor.estado_visible(cambio), ("efectivo", "Efectivo"))

    def test_estados_visibles(self):
        casos = {
            "activo": ("activo", "Activo"),
            "cancelado_alumno": ("cancelado_alumno", "Cancelado por el estudiante"),
            "cancelado_admin": ("cancelado_admin", "Cancelado administrativamente"),
        }
        for estado, esperado in casos.items():
            with self.subTest(estado=estado):
                cambio = CambioTransitorio(inscripcion=self.ins1, actividad=self.actividad,
                                           turno_origen=self.turno_a, turno_destino=self.turno_b,
                                           estado=estado)
                self.assertEqual(motor.estado_visible(cambio), esperado)

    def test_filtro_por_fecha_de_solicitud(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b, estado="cancelado_alumno")
        hoy = timezone.localdate()
        _, historial = motor.mis_cambios(self.al1.usuario, desde=hoy, hasta=hoy)
        self.assertEqual(historial.count(), 1)
        _, historial = motor.mis_cambios(self.al1.usuario, desde=hoy + timedelta(days=1))
        self.assertEqual(historial.count(), 0)
        _, historial = motor.mis_cambios(self.al1.usuario, hasta=hoy - timedelta(days=1))
        self.assertEqual(historial.count(), 0)

    def test_cada_estudiante_ve_solo_lo_suyo(self):
        self.solicitar(alumno=self.al1)
        activos, historial = motor.mis_cambios(self.al2.usuario)
        self.assertEqual((list(activos), list(historial)), ([], []))

    def test_puede_cancelar_depende_del_plazo(self):
        cambio = self.solicitar()
        self.assertTrue(motor.puede_cancelar(cambio))
        Catedra.objects.filter(pk=self.catedra.pk).update(anticipacion_minutos=60 * 24 * 10)
        cambio = CambioTransitorio.objects.select_related(
            "actividad__unidad__cursada__catedra", "turno_destino").get(pk=cambio.pk)
        self.assertFalse(motor.puede_cancelar(cambio))

    def test_solo_estudiantes(self):
        with self.assertRaises(PermissionDenied):
            motor.mis_cambios(self.doc1.usuario)


# ---------------------------------------------------------------- Vistas
class VistasCambiosTests(BaseCambios):
    def entrar(self, perfil):
        self.client.force_login(perfil.usuario)

    def mensajes(self, respuesta):
        return [m.message for m in get_messages(respuesta.wsgi_request)]

    def test_sin_sesion_y_personal_docente(self):
        cambio = self.solicitar()
        urls = [reverse("SCT:mis_cambios"), reverse("SCT:comprobante_cambio", args=[cambio.pk]),
                reverse("SCT:cancelar_mi_cambio", args=[cambio.pk])]
        for url in urls:
            with self.subTest(url=url):
                self.client.logout()
                self.assertEqual(self.client.get(url).status_code, 302)
                self.entrar(self.doc1)
                self.assertEqual(self.client.get(url).status_code, 302)
        self.client.logout()
        self.assertEqual(self.client.post(reverse("SCT:solicitar_cambio"), {}).status_code, 302)
        self.entrar(self.admin)
        self.assertEqual(self.client.post(reverse("SCT:solicitar_cambio"), {"turno": 1}).status_code, 302)

    def test_solicitar_solo_acepta_post(self):
        self.entrar(self.al1)
        self.assertEqual(self.client.get(reverse("SCT:solicitar_cambio")).status_code, 405)

    def test_solicitud_exitosa_lleva_al_comprobante(self):
        self.entrar(self.al1)
        r = self.client.post(reverse("SCT:solicitar_cambio"), {"turno": self.turno_b.pk, "cursada": self.cursada.pk})
        cambio = CambioTransitorio.objects.get()
        self.assertRedirects(r, reverse("SCT:comprobante_cambio", args=[cambio.pk]),
                             fetch_redirect_response=False)
        r = self.client.get(reverse("SCT:comprobante_cambio", args=[cambio.pk]))
        self.assertContains(r, "90001/1")
        self.assertContains(r, "Aula B")
        self.assertContains(r, "Comisión 1")

    def test_rechazo_vuelve_al_cronograma_con_el_motivo(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(capacidad=1)
        self.entrar(self.al1)
        r = self.client.post(reverse("SCT:solicitar_cambio"), {"turno": self.turno_b.pk, "cursada": self.cursada.pk})
        self.assertRedirects(r, reverse("SCT:cronograma") + f"?cursada={self.cursada.pk}",
                             fetch_redirect_response=False)
        self.assertTrue(any("cupos" in m for m in self.mensajes(r)))
        self.assertFalse(CambioTransitorio.objects.exists())

    def test_turno_inexistente_o_dato_invalido_da_404(self):
        self.entrar(self.al1)
        url = reverse("SCT:solicitar_cambio")
        self.assertEqual(self.client.post(url, {"turno": 99999}).status_code, 404)
        self.assertEqual(self.client.post(url, {"turno": "abc"}).status_code, 404)
        self.assertEqual(self.client.post(url, {}).status_code, 404)

    def test_comprobante_ajeno_da_404(self):
        cambio = self.solicitar(alumno=self.al1)
        self.entrar(self.al2)
        self.assertEqual(self.client.get(reverse("SCT:comprobante_cambio", args=[cambio.pk])).status_code, 404)

    def test_mis_cambios(self):
        self.solicitar()
        self.entrar(self.al1)
        r = self.client.get(reverse("SCT:mis_cambios"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context["activos"]), 1)
        self.assertTrue(r.context["activos"][0].cancelable)
        r = self.client.get(reverse("SCT:mis_cambios"), {"desde": "2030-02-01", "hasta": "2030-01-01"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "anterior o igual")

    def test_cancelar_desde_la_pantalla(self):
        cambio = self.solicitar()
        url = reverse("SCT:cancelar_mi_cambio", args=[cambio.pk])
        self.entrar(self.al1)
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url)
        self.assertRedirects(r, reverse("SCT:mis_cambios"), fetch_redirect_response=False)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "cancelado_alumno")

    def test_cancelar_sin_lugar_muestra_el_motivo(self):
        cambio = self.solicitar()
        Turno.objects.filter(pk=self.turno_a.pk).update(capacidad=1)
        self.entrar(self.al1)
        r = self.client.post(reverse("SCT:cancelar_mi_cambio", args=[cambio.pk]))
        self.assertRedirects(r, reverse("SCT:mis_cambios"), fetch_redirect_response=False)
        self.assertTrue(any("vacantes" in m for m in self.mensajes(r)))
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_cancelar_el_de_otro_da_404(self):
        cambio = self.solicitar(alumno=self.al1)
        self.entrar(self.al2)
        url = reverse("SCT:cancelar_mi_cambio", args=[cambio.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 404)
