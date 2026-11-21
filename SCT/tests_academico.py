from datetime import datetime, time, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from SCT.forms.academico import formulario
from SCT.models import (
    Actividad, AsignacionDocente, CambioTransitorio, Catedra, Comision,
    Cursada, EventoAuditoria, Inscripcion, PerfilUsuario, Turno, TurnoComision,
)
from SCT.services.academico import (
    alcance, cronograma_alumno, cupos, eliminar_actividad, exigir_gestion, guardar,
)
from SCT.tests import RestriccionesSCTTests


class AcademicoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        RestriccionesSCTTests.setUpTestData.__func__(cls)
        cls.admin = cls.cuenta("admin", "administrador")
        cls.docente = cls.cuenta("docente", "docente")
        cls.alumno.usuario.is_active = True
        cls.alumno.usuario.save()
        cls.ajena = Catedra.objects.create(nombre="Cátedra ajena", codigo="AJENA")
        AsignacionDocente.objects.create(
            docente=cls.docente.perfilusuario, comision=cls.comision,
            unidad=cls.actividad.unidad, modalidad="fija",
        )
        inicio = timezone.localdate() + timedelta(days=3)
        unidad = cls.actividad.unidad
        unidad.fecha_inicio = inicio
        unidad.fecha_fin = inicio + timedelta(days=13)
        unidad.save()
        catedra = cls.cursada.catedra
        catedra.anticipacion_minutos = 60
        catedra.dias_apertura = 7
        catedra.limite_sct_por_defecto = 5
        catedra.save()
        for i, turno in enumerate(cls.turnos):
            turno.inicio = timezone.make_aware(datetime.combine(inicio + timedelta(days=i), time(10)))
            turno.fin = turno.inicio + timedelta(hours=2)
            turno.aula = f"Aula {i}"
            turno.save()
        TurnoComision.objects.create(turno=cls.turnos[0], comision=cls.comision, tipo_vinculo="habitual")

    @staticmethod
    def cuenta(nombre, rol):
        usuario = get_user_model().objects.create_user(nombre, password="clave-de-prueba-2026")
        PerfilUsuario.objects.create(usuario=usuario, rol=rol, correo=f"{nombre}@example.com")
        return usuario

    def test_gestion_requiere_rol_y_el_alumno_entra_al_cronograma(self):
        for usuario in (AnonymousUser(), self.alumno.usuario):
            with self.assertRaises(PermissionDenied):
                exigir_gestion(usuario, "turnos")
        self.client.force_login(self.alumno.usuario)
        self.assertRedirects(self.client.get(reverse("SCT:inicio")), reverse("SCT:cronograma"))
        self.assertEqual(self.client.get(reverse("SCT:cronograma")).status_code, 200)
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("SCT:inicio")), reverse("SCT:padron"))

    def test_superusuario_sin_perfil_no_recibe_permisos(self):
        tecnico = get_user_model().objects.create_superuser("root", "root@example.com", "clave-prueba")
        self.client.force_login(tecnico)
        self.assertEqual(self.client.get(reverse("SCT:inicio")).status_code, 403)

    def test_docente_no_puede_abrir_ni_editar_catedra_ajena(self):
        self.assertFalse(alcance(self.docente, Catedra).filter(pk=self.ajena.pk).exists())
        datos = {
            "nombre": "Cambio ajeno", "codigo": self.ajena.codigo,
            "anticipacion_minutos": 60, "dias_apertura": 7, "limite_sct_por_defecto": 3,
        }
        form = formulario("catedras")(datos, instance=self.ajena, user=self.docente)
        with self.assertRaises(Catedra.DoesNotExist):
            guardar(self.docente, "catedras", form)
        self.ajena.refresh_from_db()
        self.assertEqual(self.ajena.nombre, "Cátedra ajena")
        datos["codigo"] = "NUEVA"
        form_nuevo = formulario("catedras")(datos, user=self.docente)
        with self.assertRaises(PermissionDenied):
            guardar(self.docente, "catedras", form_nuevo)

    def test_politica_se_guarda_y_audita(self):
        catedra = self.cursada.catedra
        form = formulario("catedras")({
            "nombre": catedra.nombre, "codigo": catedra.codigo,
            "anticipacion_minutos": 90, "dias_apertura": 8, "limite_sct_por_defecto": 3,
        }, instance=catedra, user=self.docente)
        guardar(self.docente, "catedras", form)
        catedra.refresh_from_db()
        self.assertEqual(catedra.anticipacion_minutos, 90)
        evento = EventoAuditoria.objects.get(operacion="edicion_academica")
        self.assertEqual(evento.actor, self.docente)
        self.assertEqual(evento.despues["anticipacion_minutos"], 90)

    def datos_turno(self, **cambios):
        inicio = self.turnos[0].inicio + timedelta(days=4)
        datos = dict(actividad=self.actividad.pk, inicio=inicio.strftime("%Y-%m-%dT%H:%M"),
                     fin=(inicio + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
                     aula="Nueva aula", capacidad=5, comisiones=[self.comision.pk])
        datos.update(cambios)
        return datos

    def test_recuperacion_restringida_desde_formulario(self):
        form = formulario("turnos")(self.datos_turno(es_recuperacion="on"), user=self.docente)
        turno = guardar(self.docente, "turnos", form)
        self.assertTrue(turno.es_recuperacion)
        self.assertEqual(turno.turnocomision_set.get().tipo_vinculo, "habilitada")
        self.assertTrue(EventoAuditoria.objects.filter(entidad="turno", entidad_id=turno.pk).exists())

    def test_turno_rechaza_comision_de_otra_cursada(self):
        comision = Comision.objects.create(cursada=self.otra_cursada, numero=3)
        form = formulario("turnos")(self.datos_turno(comisiones=[comision.pk]), user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn("comisiones", form.errors)

    def test_no_se_puede_inyectar_catedra_ajena_en_formulario(self):
        cursada = Cursada.objects.create(catedra=self.ajena, periodo="2026")
        form = formulario("unidades")({
            "cursada": cursada.pk, "numero": 1, "fecha_inicio": "2026-11-20", "fecha_fin": "2026-12-01",
        }, user=self.docente)
        self.assertFalse(form.is_valid())
        self.assertIn("cursada", form.errors)

    def test_rechaza_solapamiento_de_aula(self):
        datos = self.datos_turno(es_recuperacion="on",
            inicio=timezone.localtime(self.turnos[0].inicio).strftime("%Y-%m-%dT%H:%M"),
            fin=timezone.localtime(self.turnos[0].fin).strftime("%Y-%m-%dT%H:%M"), aula="Aula 0")
        form = formulario("turnos")(datos, user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn("aula", form.errors)

    def test_rechaza_horario_invertido_y_capacidad_insuficiente(self):
        datos = self.datos_turno(fin="2020-01-01T09:00", capacidad=0)
        form = formulario("turnos")(datos, user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn("fin", form.errors)
        self.assertIn("capacidad", form.errors)

    def test_solo_alumno_autorizado_ve_recuperacion(self):
        turno = self.turnos[1]
        turno.es_recuperacion = True
        turno.save()
        otra = Comision.objects.create(cursada=self.cursada, numero=3)
        enlace = TurnoComision.objects.create(turno=turno, comision=otra, tipo_vinculo="habilitada")
        visibles = lambda: [f["turno"].pk for f in cronograma_alumno(self.alumno.usuario)]
        self.assertNotIn(turno.pk, visibles())
        enlace.comision = self.comision
        enlace.save()
        self.assertIn(turno.pk, visibles())

    def test_ventana_y_estado_del_cronograma(self):
        unidad = self.actividad.unidad
        unidad.apertura_sct = timezone.now() + timedelta(days=10)
        unidad.save()
        self.assertFalse(any(f["habilitado"] for f in cronograma_alumno(self.alumno.usuario)))
        unidad.apertura_sct = timezone.now() - timedelta(days=1)
        unidad.save()
        self.assertTrue(any(f["habilitado"] for f in cronograma_alumno(self.alumno.usuario)))
        self.actividad.estado = "cancelado"
        self.actividad.save()
        self.assertEqual(cronograma_alumno(self.alumno.usuario), [])

    def test_cupos_descuentan_salidas_y_agregan_entradas(self):
        self.assertEqual(cupos(self.turnos[0])[0], 9)
        CambioTransitorio.objects.create(
            inscripcion=self.inscripcion, actividad=self.actividad,
            turno_origen=self.turnos[0], turno_destino=self.turnos[1],
        )
        self.assertEqual(cupos(self.turnos[0])[0], 10)
        self.assertEqual(cupos(self.turnos[1])[0], 9)

    def test_baja_conserva_historia(self):
        self.assertEqual(self.actividad.estado, "habilitado")
        eliminar_actividad(self.admin, self.actividad.pk)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "cancelado")
        self.assertTrue(EventoAuditoria.objects.filter(operacion="baja_actividad").exists())

    def test_actividad_con_sct_no_se_elimina(self):
        CambioTransitorio.objects.create(
            inscripcion=self.inscripcion, actividad=self.actividad,
            turno_origen=self.turnos[0], turno_destino=self.turnos[1],
        )
        with self.assertRaisesMessage(ValidationError, "La actividad tiene SCT vinculados"):
            eliminar_actividad(self.admin, self.actividad.pk)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "habilitado")

    def test_baja_rechaza_a_un_alumno(self):
        with self.assertRaises(PermissionDenied):
            eliminar_actividad(self.alumno.usuario, self.actividad.pk)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "habilitado")

    def test_rutas_de_las_pantallas_de_gestion_eliminadas(self):
        self.client.force_login(self.admin)
        for ruta in (
            "/academico/turnos/", "/academico/turnos/crear/",
            f"/academico/turnos/{self.turnos[0].pk}/",
            f"/academico/actividad/{self.actividad.pk}/baja/",
        ):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 404)
                self.assertEqual(self.client.post(ruta).status_code, 404)

    def test_editar_actividad_con_sct_no_modifica_ni_audita(self):
        CambioTransitorio.objects.create(
            inscripcion=self.inscripcion, actividad=self.actividad,
            turno_origen=self.turnos[0], turno_destino=self.turnos[1],
        )
        form = formulario("actividades")({
            "nombre": "Nombre nuevo", "unidad": self.actividad.unidad_id, "tipo": self.actividad.tipo_id,
        }, instance=self.actividad, user=self.admin)
        with self.assertRaisesMessage(ValidationError, "tiene SCT vinculados"):
            guardar(self.admin, "actividades", form)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.nombre, "TP 1")
        self.assertFalse(EventoAuditoria.objects.exists())

    def test_regulares_pendientes_de_activar_tambien_ocupan_cupo(self):
        self.alumno.usuario.is_active = False
        self.alumno.usuario.save()
        self.assertEqual(cupos(self.turnos[0])[0], 9)

    def test_ingreso_real_en_raiz_y_cierre_requiere_sesion(self):
        self.assertEqual(self.client.get("/ingresar/").status_code, 404)
        self.assertRedirects(self.client.get("/salir/"), reverse("SCT:inicio") + "?next=/salir/")

    @override_settings(DEBUG=False)
    def test_cronograma_requiere_sesion_fuera_de_demo(self):
        self.assertEqual(self.client.get(reverse("SCT:cronograma")).status_code, 403)

    def test_registro_incompleto_no_se_persiste(self):
        form = formulario("actividades")({
            "nombre": "", "unidad": self.actividad.unidad_id, "tipo": self.actividad.tipo_id,
        }, user=self.admin)
        with self.assertRaises(ValidationError):
            guardar(self.admin, "actividades", form)
        self.assertEqual(Actividad.objects.count(), 1)
        self.assertFalse(EventoAuditoria.objects.exists())

    @override_settings(DEBUG=True, SCT_ACCESO_DEMO=False)
    def test_demo_distingue_comision_propia_y_turnos_alternativos(self):
        call_command("cargar_demo_academico", stdout=StringIO())
        inicio = reverse("SCT:cronograma")
        respuesta = self.client.get(inicio, {"comision": "2"})
        self.assertContains(respuesta, "Vista de estudiante")
        self.assertContains(respuesta, "Tu comisión: <strong>Comisión 1</strong>", html=True)
        self.assertContains(respuesta, "Tu turno habitual")
        self.assertContains(respuesta, "Turnos alternativos")
        self.assertContains(respuesta, "Aula Demo 3")
        self.assertContains(respuesta, "Sin cupo")
        self.assertNotContains(respuesta, "TP 1")
        self.assertEqual(respuesta.context["numeros_destino"], list(range(2, 9)))
        grupos = list(respuesta.context["actividades"])
        self.assertTrue(grupos)
        for grupo in grupos:
            self.assertEqual(grupo["comision"], 1)
            self.assertTrue(grupo["habituales"])
            self.assertEqual(len(grupo["alternativos"]), 7)

    @override_settings(DEBUG=True, SCT_ACCESO_DEMO=False)
    def test_filtrar_destino_conserva_habitual_y_recuperaciones_autorizadas(self):
        call_command("cargar_demo_academico", stdout=StringIO())
        respuesta = self.client.get(reverse("SCT:cronograma"), {"destino": "6"})
        self.assertContains(respuesta, '<option value="6" selected>Comisión 6</option>', html=True)
        grupos = list(respuesta.context["actividades"])
        self.assertEqual(len(grupos), 2)
        for grupo in grupos:
            self.assertEqual(grupo["comision"], 1)
            self.assertEqual(len(grupo["habituales"]), 1)
            self.assertEqual([fila["comisiones"] for fila in grupo["alternativos"]], [[6]])
        self.assertEqual(sum(len(grupo["recuperaciones"]) for grupo in grupos), 1)

    @override_settings(DEBUG=True)
    def test_demo_es_repetible_y_los_perfiles_no_pueden_autenticarse(self):
        salida = StringIO()
        call_command("cargar_demo_academico", stdout=salida)
        cantidad = Turno.objects.count()
        call_command("cargar_demo_academico", stdout=salida)
        self.assertEqual(Turno.objects.count(), cantidad)
        alumno = get_user_model().objects.get(username="alumno_demo")
        self.assertFalse(alumno.is_active)
        self.assertFalse(alumno.has_usable_password())
