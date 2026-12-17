"""Pruebas de las operaciones administrativas sobre SCT: RF10, RF19 y RF20."""
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Actividad, CambioTransitorio, Catedra, EventoAuditoria, Inscripcion,
    MembresiaDocente, PerfilUsuario, Turno, Unidad,
)
from SCT.services import docentes as doc
from SCT.services import sct_admin as adm
from SCT.tests_docentes import BaseDocentes, crear_perfil, crear_sct, crear_turno


class BaseSctAdmin(BaseDocentes):
    """Agrega una segunda cátedra con su docente, para probar el alcance."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        otra = Catedra.objects.create(nombre="Histología", codigo="T-HIS")
        cls.doc4 = crear_perfil("doc4", "docente", "Otro", "Docente4")
        MembresiaDocente.objects.create(docente=cls.doc4, catedra=otra)

    def turno_pasado(self):
        return crear_turno(self.actividad, timezone.now() - timedelta(days=2), "Aula P", [self.com2])


# ---------------------------------------------------------------- RF19
class CancelacionTests(BaseSctAdmin):
    MOTIVO = "A pedido del estudiante"

    def cancelar(self, cambio, actor=None, motivo=None):
        return adm.cancelar_sct_administrativo(
            (actor or self.doc1).usuario, cambio.pk, self.MOTIVO if motivo is None else motivo,
        )

    def test_cancelacion_con_lugar_en_origen(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        self.cancelar(cambio)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "cancelado_admin")
        self.assertEqual(cambio.cancelado_por, self.doc1.usuario)
        self.assertEqual(cambio.motivo_cancelacion, self.MOTIVO)
        self.assertIsNotNone(cambio.fecha_cancelacion)
        self.assertFalse(cambio.reubicacion_pendiente)
        evento = EventoAuditoria.objects.get(operacion="RF19")
        self.assertEqual(evento.actor, self.doc1.usuario)
        self.assertEqual(evento.justificacion, self.MOTIVO)
        self.assertEqual(evento.entidad_id, cambio.pk)

    def test_el_alumno_vuelve_a_su_turno(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        self.cancelar(cambio)
        regulares_a, _ = doc.esperados(self.turno_a)
        _, externos_b = doc.esperados(self.turno_b)
        self.assertIn("90001/1", {i.alumno.legajo for i in regulares_a})
        self.assertEqual(externos_b, [])

    def test_origen_sin_lugar_queda_pendiente_de_reubicacion(self):
        Turno.objects.filter(pk=self.turno_a.pk).update(capacidad=1)
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        self.cancelar(cambio)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "cancelado_admin")
        self.assertTrue(cambio.reubicacion_pendiente)
        regulares_a, _ = doc.esperados(self.turno_a)
        regulares_b, externos_b = doc.esperados(self.turno_b)
        todos = {i.alumno.legajo for i in regulares_a + regulares_b + externos_b}
        self.assertNotIn("90001/1", todos)

    def test_origen_no_operativo_no_queda_pendiente(self):
        for estado in ("suspendido", "cancelado"):
            with self.subTest(estado=estado):
                Turno.objects.filter(pk=self.turno_a.pk).update(estado=estado)
                cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
                self.cancelar(cambio)
                cambio.refresh_from_db()
                # Si la clase de origen no se dicta, no hay plaza a la que volver:
                # el caso se resuelve con una recuperación, no con reubicación.
                self.assertFalse(cambio.reubicacion_pendiente)

    def test_motivo_obligatorio_y_sin_cambios_si_falla(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        for motivo in ("", "   "):
            with self.subTest(motivo=motivo), self.assertRaises(ValidationError):
                self.cancelar(cambio, motivo=motivo)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")
        self.assertFalse(EventoAuditoria.objects.filter(operacion="RF19").exists())

    def test_cambio_ya_cancelado(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        self.cancelar(cambio)
        with self.assertRaises(ValidationError):
            self.cancelar(cambio)

    def test_solo_cambios_activos(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b, estado="efectivo")
        with self.assertRaises(ValidationError):
            self.cancelar(cambio)

    def test_turno_de_destino_ya_comenzado(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_pasado())
        with self.assertRaises(ValidationError):
            self.cancelar(cambio)

    def test_estudiante_no_puede(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        with self.assertRaises(PermissionDenied):
            self.cancelar(cambio, actor=self.al1)

    def test_docente_de_otra_catedra(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        with self.assertRaises(CambioTransitorio.DoesNotExist):
            self.cancelar(cambio, actor=self.doc4)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_alcance_de_la_consulta(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b)
        self.assertEqual(adm.cambios_en_alcance(self.doc1.usuario).count(), 1)
        self.assertEqual(adm.cambios_en_alcance(self.doc4.usuario).count(), 0)
        with self.assertRaises(PermissionDenied):
            adm.cambios_en_alcance(self.al1.usuario)


# ---------------------------------------------------------------- RF10
class SuspensionTests(BaseSctAdmin):
    def suspender(self, turno, estado="suspendido", actor=None, motivo="Paro docente"):
        return adm.suspender_turno_y_cancelar_sct(
            (actor or self.doc1).usuario, turno.pk, estado, motivo,
        )

    def test_suspender_turno_cancela_los_sct_hacia_el(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        resultado = self.suspender(self.turno_b)
        self.assertEqual(resultado, {"cancelados": 1, "pendientes": 0})
        self.turno_b.refresh_from_db()
        cambio.refresh_from_db()
        self.assertEqual(self.turno_b.estado, "suspendido")
        self.assertEqual(cambio.estado, "cancelado_admin")
        self.assertEqual(cambio.cancelado_por, self.doc1.usuario)
        self.assertFalse(cambio.reubicacion_pendiente)
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF10").count(), 1)
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF10_cancelacion_sct").count(), 1)

    def test_cancelar_turno(self):
        self.suspender(self.turno_b, estado="cancelado")
        self.turno_b.refresh_from_db()
        self.assertEqual(self.turno_b.estado, "cancelado")

    def test_origen_sin_lugar_deja_pendientes(self):
        Turno.objects.filter(pk=self.turno_a.pk).update(capacidad=1)
        crear_sct(self.ins1, self.turno_a, self.turno_b)
        resultado = self.suspender(self.turno_b)
        self.assertEqual(resultado, {"cancelados": 1, "pendientes": 1})
        evento = EventoAuditoria.objects.get(operacion="RF10")
        self.assertEqual(evento.despues["pendientes_reubicacion"], 1)

    def test_no_cancela_los_sct_que_salen_del_turno_suspendido(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        resultado = self.suspender(self.turno_a)
        self.assertEqual(resultado["cancelados"], 0)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_no_toca_los_sct_cuyo_destino_ya_ocurrio(self):
        pasado = self.turno_pasado()
        Turno.objects.filter(pk=pasado.pk).update(fin=timezone.now() + timedelta(hours=1))
        cambio = crear_sct(self.ins1, self.turno_a, pasado)
        resultado = self.suspender(pasado)
        self.assertEqual(resultado["cancelados"], 0)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")

    def test_validaciones(self):
        with self.assertRaises(ValidationError):
            self.suspender(self.turno_b, estado="habilitado")
        with self.assertRaises(ValidationError):
            self.suspender(self.turno_b, motivo="  ")
        with self.assertRaises(ValidationError):
            self.suspender(self.turno_pasado())
        self.turno_b.refresh_from_db()
        self.assertEqual(self.turno_b.estado, "habilitado")
        self.assertFalse(EventoAuditoria.objects.filter(operacion="RF10").exists())

    def test_no_repite_ni_reabre(self):
        self.suspender(self.turno_b)
        with self.assertRaises(ValidationError):
            self.suspender(self.turno_b)
        self.suspender(self.turno_b, estado="cancelado")
        with self.assertRaises(ValidationError):
            self.suspender(self.turno_b, estado="suspendido")

    def test_permisos(self):
        with self.assertRaises(PermissionDenied):
            self.suspender(self.turno_b, actor=self.al1)
        with self.assertRaises(Turno.DoesNotExist):
            self.suspender(self.turno_b, actor=self.doc4)

    def test_suspender_actividad_cancela_todo_sin_pendientes(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        resultado = adm.suspender_actividad_y_cancelar_sct(
            self.doc1.usuario, self.actividad.pk, "suspendido", "Problema edilicio",
        )
        # El origen pertenece a la misma actividad suspendida: no hay turno al que
        # reubicar, así que no se marca pendiente (D16).
        self.assertEqual(resultado, {"cancelados": 1, "pendientes": 0})
        self.actividad.refresh_from_db()
        cambio.refresh_from_db()
        self.assertEqual(self.actividad.estado, "suspendido")
        self.assertFalse(cambio.reubicacion_pendiente)
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF10").count(), 1)

    def test_suspender_actividad_de_otra_catedra(self):
        with self.assertRaises(self.actividad.__class__.DoesNotExist):
            adm.suspender_actividad_y_cancelar_sct(
                self.doc4.usuario, self.actividad.pk, "suspendido", "x",
            )


# ---------------------------------------------------------------- RF20
class ExcepcionalTests(BaseSctAdmin):
    def crear(self, inscripcion=None, turno=None, actor=None, justificacion="Superposición con examen"):
        return adm.crear_sct_excepcional(
            (actor or self.doc1).usuario, (inscripcion or self.ins1).pk,
            (turno or self.turno_b).pk, justificacion,
        )

    def test_creacion_exitosa_y_auditada(self):
        cambio = self.crear()
        self.assertTrue(cambio.es_excepcional)
        self.assertEqual(cambio.estado, "activo")
        self.assertEqual(cambio.creado_por, self.doc1.usuario)
        self.assertEqual(cambio.turno_origen, self.turno_a)
        self.assertEqual(cambio.turno_destino, self.turno_b)
        self.assertEqual(cambio.justificacion, "Superposición con examen")
        evento = EventoAuditoria.objects.get(operacion="RF20")
        self.assertEqual(evento.justificacion, "Superposición con examen")
        self.assertFalse(evento.despues["sobrecupo"])
        _, externos = doc.esperados(self.turno_b)
        self.assertEqual({i.alumno.legajo for i in externos}, {"90001/1"})

    def test_permite_sobrecupo_y_lo_registra(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(capacidad=1)
        cambio = self.crear()
        self.assertTrue(cambio.pk)
        evento = EventoAuditoria.objects.get(operacion="RF20")
        self.assertTrue(evento.despues["sobrecupo"])

    def test_justificacion_obligatoria(self):
        for texto in ("", "   "):
            with self.subTest(texto=texto), self.assertRaises(ValidationError):
                self.crear(justificacion=texto)
        self.assertFalse(CambioTransitorio.objects.exists())

    def test_no_permite_el_turno_habitual(self):
        with self.assertRaises(ValidationError):
            self.crear(turno=self.turno_a)

    def test_un_solo_cambio_activo_por_actividad(self):
        self.crear()
        with self.assertRaises(ValidationError):
            self.crear()
        self.assertEqual(CambioTransitorio.objects.count(), 1)

    def test_inscripcion_dada_de_baja(self):
        Inscripcion.objects.filter(pk=self.ins1.pk).update(fecha_baja=timezone.now())
        with self.assertRaises(ValidationError):
            self.crear()

    def test_cuenta_desactivada(self):
        PerfilUsuario.objects.filter(pk=self.al1.pk).update(desactivado_en=timezone.now())
        with self.assertRaises(ValidationError):
            self.crear()

    def test_turno_no_habilitado_o_pasado(self):
        Turno.objects.filter(pk=self.turno_b.pk).update(estado="suspendido")
        with self.assertRaises(ValidationError):
            self.crear()
        with self.assertRaises(ValidationError):
            self.crear(turno=self.turno_pasado())

    def test_permisos(self):
        with self.assertRaises(PermissionDenied):
            self.crear(actor=self.al1)
        with self.assertRaises(PermissionDenied):
            self.crear(actor=self.doc4)
        self.assertFalse(CambioTransitorio.objects.exists())

    def test_recuperacion_restringida_a_comisiones_habilitadas(self):
        recuperacion = crear_turno(self.actividad, self.inicio + timedelta(days=1),
                                   "Aula R", [self.com2], recuperacion=True)
        with self.assertRaises(ValidationError):
            self.crear(inscripcion=self.ins1, turno=recuperacion)
        cambio = self.crear(inscripcion=self.ins3, turno=recuperacion)
        self.assertEqual(cambio.turno_origen, self.turno_b)

    def test_resuelve_la_reubicacion_pendiente(self):
        pendiente = crear_sct(self.ins1, self.turno_a, self.turno_b,
                              estado="cancelado_admin", reubicacion_pendiente=True)
        self.crear()
        pendiente.refresh_from_db()
        self.assertFalse(pendiente.reubicacion_pendiente)
        evento = EventoAuditoria.objects.get(operacion="RF20")
        self.assertEqual(evento.despues["reubicaciones_resueltas"], [pendiente.pk])

    def test_busqueda_por_legajo(self):
        self.assertEqual(
            adm.inscripcion_por_legajo(self.doc1.usuario, "90001/1", self.turno_b), self.ins1,
        )
        with self.assertRaises(ValidationError):
            adm.inscripcion_por_legajo(self.doc1.usuario, "00000/0", self.turno_b)


# ---------------------------------------------------------------- Vistas
class VistasSctAdminTests(BaseSctAdmin):
    def entrar(self, perfil):
        self.client.force_login(perfil.usuario)

    def urls(self, cambio):
        return [
            reverse("SCT:docente_cambios"), reverse("SCT:docente_excepcional"),
            reverse("SCT:docente_cambio_cancelar", args=[cambio.pk]),
            reverse("SCT:docente_turno_suspender", args=[self.turno_b.pk]),
            reverse("SCT:docente_actividad_suspender", args=[self.actividad.pk]),
        ]

    def test_sin_sesion_y_estudiante(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        for url in self.urls(cambio):
            with self.subTest(url=url):
                self.client.logout()
                self.assertEqual(self.client.get(url).status_code, 302)
                self.entrar(self.al1)
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_listado_respeta_el_alcance_y_busca(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b)
        url = reverse("SCT:docente_cambios")
        self.entrar(self.doc1)
        self.assertEqual(self.client.get(url).context["pagina"].paginator.count, 1)
        self.assertEqual(self.client.get(url, {"buscar": "90001"}).context["pagina"].paginator.count, 1)
        self.assertEqual(self.client.get(url, {"buscar": "90009"}).context["pagina"].paginator.count, 0)
        self.entrar(self.doc4)
        self.assertEqual(self.client.get(url).context["pagina"].paginator.count, 0)

    def test_cancelar_cambio(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        url = reverse("SCT:docente_cambio_cancelar", args=[cambio.pk])
        self.entrar(self.doc1)
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {"motivo": ""})
        self.assertEqual(r.status_code, 200)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "activo")
        r = self.client.post(url, {"motivo": "Regularización"})
        self.assertRedirects(r, reverse("SCT:docente_cambios"), fetch_redirect_response=False)
        cambio.refresh_from_db()
        self.assertEqual(cambio.estado, "cancelado_admin")

    def test_cancelar_cambio_ajeno_da_404(self):
        cambio = crear_sct(self.ins1, self.turno_a, self.turno_b)
        self.entrar(self.doc4)
        url = reverse("SCT:docente_cambio_cancelar", args=[cambio.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"motivo": "x"}).status_code, 404)

    def test_suspender_turno(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b)
        url = reverse("SCT:docente_turno_suspender", args=[self.turno_b.pk])
        self.entrar(self.doc1)
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {"estado": "suspendido", "motivo": "Paro"})
        self.assertRedirects(r, reverse("SCT:docente_turnos"), fetch_redirect_response=False)
        self.turno_b.refresh_from_db()
        self.assertEqual(self.turno_b.estado, "suspendido")
        self.assertEqual(CambioTransitorio.objects.get().estado, "cancelado_admin")

    def test_suspender_turno_ofrece_botones_propios_con_modales(self):
        self.entrar(self.doc1)
        url = reverse("SCT:docente_turno_suspender", args=[self.turno_b.pk])

        pantalla = self.client.get(url)

        self.assertContains(pantalla, 'name="estado" value="suspendido"')
        self.assertContains(pantalla, 'name="estado" value="cancelado"')
        self.assertContains(pantalla, "boton--advertencia-solid")
        self.assertContains(pantalla, "boton--peligro-solid")
        self.assertContains(pantalla, 'data-confirmacion-tono="advertencia"')
        self.assertContains(pantalla, 'data-confirmacion-tono="peligro"')
        self.assertContains(pantalla, 'data-confirmacion-modal="true"')
        self.assertNotContains(pantalla, '<select name="estado"')

    def test_suspender_turno_ajeno_da_404(self):
        self.entrar(self.doc4)
        url = reverse("SCT:docente_turno_suspender", args=[self.turno_b.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_suspender_actividad(self):
        url = reverse("SCT:docente_actividad_suspender", args=[self.actividad.pk])
        self.entrar(self.admin)
        r = self.client.post(url, {"estado": "cancelado", "motivo": "Edilicio"})
        self.assertRedirects(r, reverse("SCT:docente_turnos"), fetch_redirect_response=False)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "cancelado")

    def test_cambio_excepcional(self):
        url = reverse("SCT:docente_excepcional")
        self.entrar(self.doc1)
        pantalla = self.client.get(url)
        self.assertEqual(pantalla.status_code, 200)
        self.assertContains(pantalla, 'data-confirmacion-modal="true"')
        self.assertContains(pantalla, 'data-confirmacion-tono="primario"')
        self.assertContains(pantalla, "Filtrar turnos")
        self.assertContains(pantalla, "filtros-cambio-excepcional.js")
        self.assertContains(pantalla, "boton--secundario")
        self.assertContains(pantalla, 'data-filtro-excepcional-post="cursada"')
        self.assertContains(pantalla, 'data-filtro-excepcional-post="unidad"')
        self.assertContains(pantalla, "formulario-gestion--ancho")
        self.assertContains(pantalla, "cambio-excepcional-flujo")
        html = pantalla.content.decode()
        self.assertLess(
            html.index('class="filtros-cambio-excepcional"'),
            html.index('class="cambio-excepcional__destino"'),
        )
        self.assertLess(
            html.index('class="cambio-excepcional__destino"'),
            html.index('name="legajo"'),
        )
        self.entrar(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.entrar(self.doc1)
        r = self.client.post(url, {"legajo": "00000/0", "turno": self.turno_b.pk,
                                   "justificacion": "Motivo"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(CambioTransitorio.objects.exists())
        r = self.client.post(url, {"legajo": "90001/1", "turno": self.turno_b.pk,
                                   "justificacion": "Superposición"})
        self.assertRedirects(r, reverse("SCT:docente_cambios"), fetch_redirect_response=False)
        cambio = CambioTransitorio.objects.get()
        self.assertTrue(cambio.es_excepcional)
        self.assertEqual(cambio.creado_por, self.doc1.usuario)

    def test_formulario_excepcional_filtra_turnos_por_cursada_y_unidad(self):
        unidad_dos = Unidad.objects.create(
            cursada=self.cursada, numero=2, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        actividad_dos = Actividad.objects.create(
            unidad=unidad_dos, tipo=self.actividad.tipo, nombre="TP unidad dos",
        )
        turno_dos = crear_turno(
            actividad_dos, self.inicio + timedelta(days=5), "Aula unidad dos", [self.com2],
        )
        self.entrar(self.doc1)
        url = reverse("SCT:docente_excepcional")

        todas = self.client.get(url, {"cursada": self.cursada.pk})
        self.assertEqual(
            set(todas.context["formulario"].fields["turno"].queryset),
            {self.turno_a, self.turno_b, turno_dos},
        )
        self.assertContains(
            todas,
            f'value="{turno_dos.pk}" data-cursada="{self.cursada.pk}" '
            f'data-unidad="{unidad_dos.pk}"',
        )

        por_unidad = self.client.get(
            url, {"cursada": self.cursada.pk, "unidad": unidad_dos.pk},
        )
        self.assertEqual(
            set(por_unidad.context["formulario"].fields["turno"].queryset),
            {turno_dos},
        )
        self.assertContains(por_unidad, "Unidad 2")

        rechazado = self.client.post(url, {
            "legajo": "90001/1", "cursada": self.cursada.pk,
            "unidad": unidad_dos.pk, "turno": self.turno_a.pk,
            "justificacion": "Turno de otra unidad",
        })
        self.assertEqual(rechazado.status_code, 200)
        self.assertFalse(CambioTransitorio.objects.exists())

    def test_excepcional_con_turno_fuera_de_alcance(self):
        self.entrar(self.doc4)
        r = self.client.post(reverse("SCT:docente_excepcional"), {
            "legajo": "90001/1", "turno": self.turno_b.pk, "justificacion": "x",
        })
        self.assertEqual(r.status_code, 200)
        self.assertFalse(CambioTransitorio.objects.exists())

    def test_detalle_del_turno_ofrece_suspender(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_turno", args=[self.turno_a.pk]))
        self.assertContains(r, reverse("SCT:docente_turno_suspender", args=[self.turno_a.pk]))