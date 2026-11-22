"""Pruebas del módulo docente: asignaciones (RF22), consulta (RF15) y listado CSV (RF16)."""
import csv
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Actividad, AsignacionDocente, CambioTransitorio, Catedra, Comision, Cursada,
    EventoAuditoria, Inscripcion, MembresiaDocente, PerfilUsuario, TipoActividad,
    Turno, TurnoComision, Unidad,
)
from SCT.services import docentes as doc


def crear_perfil(username, rol, nombre="Nombre", apellido="Apellido", legajo=None):
    usuario = get_user_model().objects.create_user(
        username=username, password="Clave-de-prueba-1", first_name=nombre,
        last_name=apellido, email=f"{username}@example.com",
    )
    return PerfilUsuario.objects.create(
        usuario=usuario, rol=rol, legajo=legajo, correo=f"{username}@example.com",
        email_confirmado_en=timezone.now(),
    )


def crear_turno(actividad, inicio, aula, comisiones, recuperacion=False):
    turno = Turno.objects.create(
        actividad=actividad, inicio=inicio, fin=inicio + timedelta(hours=2),
        aula=aula, capacidad=30, es_recuperacion=recuperacion,
    )
    vinculo = "habilitada" if recuperacion else "habitual"
    for comision in comisiones:
        TurnoComision.objects.create(turno=turno, comision=comision, tipo_vinculo=vinculo)
    return turno


def crear_sct(inscripcion, origen, destino, **extra):
    return CambioTransitorio.objects.create(
        inscripcion=inscripcion, actividad=origen.actividad,
        turno_origen=origen, turno_destino=destino, **extra,
    )


class BaseDocentes(TestCase):
    """Escenario: una cátedra, dos comisiones y una actividad con un turno por comisión.

    - al1 y al2 cursan en la comisión 1 (turno_a); al3 en la comisión 2 (turno_b).
    - doc1 tiene asignación fija a la comisión 1; doc2 pertenece a la cátedra sin asignaciones.
    """

    @classmethod
    def setUpTestData(cls):
        cls.catedra = Catedra.objects.create(nombre="Fisiología", codigo="T-FIS")
        cls.cursada = Cursada.objects.create(catedra=cls.catedra, periodo="2026")
        cls.com1 = Comision.objects.create(cursada=cls.cursada, numero=1)
        cls.com2 = Comision.objects.create(cursada=cls.cursada, numero=2)
        hoy = timezone.localdate()
        cls.unidad = Unidad.objects.create(
            cursada=cls.cursada, numero=1, fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=30),
        )
        tipo = TipoActividad.objects.create(nombre="TP")
        cls.actividad = Actividad.objects.create(unidad=cls.unidad, tipo=tipo, nombre="TP de prueba")
        cls.inicio = (timezone.now() + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
        cls.turno_a = crear_turno(cls.actividad, cls.inicio, "Aula A", [cls.com1])
        cls.turno_b = crear_turno(cls.actividad, cls.inicio, "Aula B", [cls.com2])

        cls.al1 = crear_perfil("al1", "alumno", "Ana", "Alfa", "90001/1")
        cls.al2 = crear_perfil("al2", "alumno", "Beto", "Beta", "90002/1")
        cls.al3 = crear_perfil("al3", "alumno", "Carla", "Gamma", "90003/1")
        cls.ins1 = Inscripcion.objects.create(alumno=cls.al1, cursada=cls.cursada, comision=cls.com1)
        cls.ins2 = Inscripcion.objects.create(alumno=cls.al2, cursada=cls.cursada, comision=cls.com1)
        cls.ins3 = Inscripcion.objects.create(alumno=cls.al3, cursada=cls.cursada, comision=cls.com2)

        cls.admin = crear_perfil("admin", "administrador")
        cls.doc1 = crear_perfil("doc1", "docente", "Dora", "Docente1")
        cls.doc2 = crear_perfil("doc2", "docente", "Dario", "Docente2")
        for docente in (cls.doc1, cls.doc2):
            MembresiaDocente.objects.create(docente=docente, catedra=cls.catedra)
        AsignacionDocente.objects.create(
            docente=cls.doc1, comision=cls.com1, unidad=cls.unidad, modalidad="fija",
        )

    def leer_csv(self, actor, turno):
        texto = doc.exportar_csv(actor.usuario, turno.pk)
        return list(csv.reader(io.StringIO(texto), delimiter=";"))


# ---------------------------------------------------------------- RF22
class AsignacionTests(BaseDocentes):
    def asignar(self, actor=None, docente=None, comision=None, modalidad="fija", turno=None):
        return doc.asignar_docente(
            (actor or self.admin).usuario, (docente or self.doc2).pk,
            (comision or self.com2).pk, self.unidad.pk, modalidad, turno.pk if turno else None,
        )

    def test_asignacion_fija_exitosa_y_auditada(self):
        a = self.asignar()
        self.assertEqual(a.modalidad, "fija")
        evento = EventoAuditoria.objects.get(operacion="RF22")
        self.assertEqual(evento.actor, self.admin.usuario)
        self.assertEqual(evento.entidad, "asignaciondocente")
        self.assertEqual(evento.entidad_id, a.pk)
        self.assertEqual(evento.catedra, self.catedra)

    def test_asignacion_rotativa_con_turno(self):
        a = self.asignar(modalidad="rotativa", turno=self.turno_b)
        self.assertEqual(a.turno, self.turno_b)

    def test_asignacion_duplicada(self):
        self.asignar()
        with self.assertRaisesMessage(ValidationError, "ya existe"):
            self.asignar()
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF22").count(), 1)

    def test_fija_no_lleva_turno(self):
        with self.assertRaises(ValidationError):
            self.asignar(modalidad="fija", turno=self.turno_b)

    def test_rotativa_requiere_turno(self):
        with self.assertRaises(ValidationError):
            self.asignar(modalidad="rotativa")

    def test_modalidad_invalida(self):
        with self.assertRaises(ValidationError):
            self.asignar(modalidad="eventual")

    def test_docente_sin_membresia_en_la_catedra(self):
        ajeno = crear_perfil("doc3", "docente")
        with self.assertRaisesMessage(ValidationError, "no pertenece"):
            self.asignar(docente=ajeno)

    def test_docente_desactivado(self):
        self.doc2.desactivado_en = timezone.now()
        self.doc2.save(update_fields=["desactivado_en"])
        with self.assertRaises(ValidationError):
            self.asignar()

    def test_solo_el_perfil_docente_puede_ser_asignado(self):
        with self.assertRaises(ValidationError):
            self.asignar(docente=self.al1)

    def test_solo_admin_asigna(self):
        for actor in (self.doc1, self.al1):
            with self.subTest(rol=actor.rol), self.assertRaises(PermissionDenied):
                self.asignar(actor=actor)
        self.assertFalse(EventoAuditoria.objects.filter(operacion="RF22").exists())


# ---------------------------------------------------------------- RF15
class AlcanceTests(BaseDocentes):
    def test_docente_con_asignacion_fija_ve_solo_su_comision(self):
        self.assertEqual(set(doc.turnos_del_docente(self.doc1.usuario)), {self.turno_a})

    def test_docente_sin_asignaciones_no_ve_nada(self):
        self.assertEqual(doc.turnos_del_docente(self.doc2.usuario).count(), 0)

    def test_asignacion_rotativa_limita_al_turno(self):
        AsignacionDocente.objects.create(
            docente=self.doc2, comision=self.com2, unidad=self.unidad,
            turno=self.turno_b, modalidad="rotativa",
        )
        self.assertEqual(set(doc.turnos_del_docente(self.doc2.usuario)), {self.turno_b})

    def test_admin_ve_todos(self):
        self.assertEqual(
            set(doc.turnos_del_docente(self.admin.usuario)), {self.turno_a, self.turno_b},
        )

    def test_estudiante_no_accede(self):
        with self.assertRaises(PermissionDenied):
            doc.turnos_del_docente(self.al1.usuario)

    def test_turno_autorizado_rechaza_turno_ajeno(self):
        with self.assertRaises(Turno.DoesNotExist):
            doc.turno_autorizado(self.doc1.usuario, self.turno_b.pk)

    def test_detalle_cuenta_regulares_y_externos(self):
        crear_sct(self.ins3, self.turno_b, self.turno_a)
        d = doc.detalle_turno(self.admin.usuario, self.turno_a.pk)
        self.assertEqual((d["regulares"], d["externos"], d["total"]), (2, 1, 3))


# ---------------------------------------------------------------- RF16
class EsperadosCsvTests(BaseDocentes):
    def legajos(self, filas):
        return {i.alumno.legajo for i in filas}

    def test_solo_regulares_sin_cambios(self):
        regulares, externos = doc.esperados(self.turno_a)
        self.assertEqual(self.legajos(regulares), {"90001/1", "90002/1"})
        self.assertEqual(externos, [])

    def test_sct_activo_mueve_al_alumno_de_origen_a_destino(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b)
        reg_a, ext_a = doc.esperados(self.turno_a)
        reg_b, ext_b = doc.esperados(self.turno_b)
        self.assertEqual(self.legajos(reg_a), {"90002/1"})
        self.assertEqual(ext_a, [])
        self.assertEqual(self.legajos(reg_b), {"90003/1"})
        self.assertEqual(self.legajos(ext_b), {"90001/1"})

    def test_sct_cancelado_no_modifica_el_listado(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b, estado="cancelado_alumno")
        reg_a, _ = doc.esperados(self.turno_a)
        _, ext_b = doc.esperados(self.turno_b)
        self.assertEqual(self.legajos(reg_a), {"90001/1", "90002/1"})
        self.assertEqual(ext_b, [])

    def test_reubicacion_pendiente_no_aparece_en_ningun_listado(self):
        crear_sct(self.ins1, self.turno_a, self.turno_b,
                  estado="cancelado_admin", reubicacion_pendiente=True)
        reg_a, _ = doc.esperados(self.turno_a)
        reg_b, ext_b = doc.esperados(self.turno_b)
        self.assertNotIn("90001/1", self.legajos(reg_a))
        self.assertNotIn("90001/1", self.legajos(reg_b) | self.legajos(ext_b))

    def test_inscripcion_dada_de_baja_no_figura(self):
        Inscripcion.objects.filter(pk=self.ins2.pk).update(fecha_baja=timezone.now())
        regulares, _ = doc.esperados(self.turno_a)
        self.assertEqual(self.legajos(regulares), {"90001/1"})

    def test_recuperacion_lista_solo_entradas_por_sct(self):
        recuperacion = crear_turno(self.actividad, self.inicio + timedelta(days=1),
                                   "Aula R", [self.com1], recuperacion=True)
        regulares, externos = doc.esperados(recuperacion)
        self.assertEqual((regulares, externos), ([], []))
        crear_sct(self.ins1, self.turno_a, recuperacion)
        regulares, externos = doc.esperados(recuperacion)
        self.assertEqual(regulares, [])
        self.assertEqual(self.legajos(externos), {"90001/1"})

    def test_csv_estructura_condicion_y_sin_duplicados(self):
        crear_sct(self.ins3, self.turno_b, self.turno_a)
        filas = self.leer_csv(self.admin, self.turno_a)
        self.assertEqual(filas[0], ["Nombre", "Apellido", "Legajo", "Condición"])
        datos = filas[1:]
        self.assertEqual(len(datos), 3)
        self.assertEqual(len({f[2] for f in datos}), 3)
        condiciones = {f[2]: f[3] for f in datos}
        self.assertEqual(condiciones, {"90001/1": "Regular", "90002/1": "Regular", "90003/1": "Externo"})

    def test_csv_usa_punto_y_coma(self):
        texto = doc.exportar_csv(self.admin.usuario, self.turno_a.pk)
        self.assertIn("Nombre;Apellido;Legajo;Condición", texto.splitlines()[0])

    def test_csv_neutraliza_formulas(self):
        usuario = get_user_model().objects.get(pk=self.al1.usuario_id)
        usuario.first_name = '=HYPERLINK("http://example.com","x")'
        usuario.last_name = "+cmd"
        usuario.save()
        datos = {f[2]: f for f in self.leer_csv(self.admin, self.turno_a)[1:]}
        self.assertTrue(datos["90001/1"][0].startswith("'="))
        self.assertTrue(datos["90001/1"][1].startswith("'+"))

    def test_csv_docente_solo_de_su_alcance(self):
        self.assertEqual(len(self.leer_csv(self.doc1, self.turno_a)), 3)
        with self.assertRaises(Turno.DoesNotExist):
            doc.exportar_csv(self.doc1.usuario, self.turno_b.pk)

    def test_csv_estudiante_denegado(self):
        with self.assertRaises(PermissionDenied):
            doc.exportar_csv(self.al1.usuario, self.turno_a.pk)


# ---------------------------------------------------------------- Vistas
class VistasTests(BaseDocentes):
    def entrar(self, perfil):
        self.client.force_login(perfil.usuario)

    def test_sin_sesion_redirige(self):
        for nombre, args in (("SCT:docente_turnos", []), ("SCT:asignaciones", []),
                             ("SCT:docente_turno", [self.turno_a.pk]),
                             ("SCT:docente_exportar", [self.turno_a.pk])):
            with self.subTest(vista=nombre):
                self.assertEqual(self.client.get(reverse(nombre, args=args)).status_code, 302)

    def test_estudiante_recibe_403_en_todas_las_pantallas(self):
        self.entrar(self.al1)
        for nombre, args in (("SCT:docente_turnos", []), ("SCT:asignaciones", []),
                             ("SCT:docente_turno", [self.turno_a.pk]),
                             ("SCT:docente_exportar", [self.turno_a.pk])):
            with self.subTest(vista=nombre):
                self.assertEqual(self.client.get(reverse(nombre, args=args)).status_code, 403)

    def test_docente_no_accede_a_asignaciones(self):
        self.entrar(self.doc1)
        self.assertEqual(self.client.get(reverse("SCT:asignaciones")).status_code, 403)
        r = self.client.post(reverse("SCT:asignaciones"), {})
        self.assertEqual(r.status_code, 403)

    def test_listado_muestra_solo_turnos_del_docente(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([t.pk for t in r.context["pagina"]], [self.turno_a.pk])

    def test_docente_sin_asignaciones_ve_lista_vacia(self):
        self.entrar(self.doc2)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["pagina"].paginator.count, 0)

    def test_admin_ve_ambos_turnos(self):
        self.entrar(self.admin)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.context["pagina"].paginator.count, 2)

    def test_filtro_de_fechas(self):
        self.entrar(self.admin)
        url = reverse("SCT:docente_turnos")
        r = self.client.get(url, {"desde": "2000-01-01", "hasta": "2000-01-02"})
        self.assertEqual(r.context["pagina"].paginator.count, 0)
        r = self.client.get(url, {"desde": "2030-01-02", "hasta": "2030-01-01"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "anterior o igual")

    def test_detalle_propio_y_ajeno(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_turno", args=[self.turno_a.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Alfa")
        self.assertNotContains(r, "Gamma")
        r = self.client.get(reverse("SCT:docente_turno", args=[self.turno_b.pk]))
        self.assertEqual(r.status_code, 404)

    def test_detalle_inexistente_da_404(self):
        self.entrar(self.admin)
        self.assertEqual(self.client.get(reverse("SCT:docente_turno", args=[99999])).status_code, 404)

    def test_exportar_descarga_csv_con_bom(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_exportar", args=[self.turno_a.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertTrue(r.content.startswith(b"\xef\xbb\xbf"))

    def test_exportar_turno_ajeno_da_404(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_exportar", args=[self.turno_b.pk]))
        self.assertEqual(r.status_code, 404)

    def test_exportar_solo_acepta_get(self):
        self.entrar(self.doc1)
        r = self.client.post(reverse("SCT:docente_exportar", args=[self.turno_a.pk]))
        self.assertEqual(r.status_code, 405)

    def test_admin_crea_asignacion_desde_la_pantalla(self):
        self.entrar(self.admin)
        url = reverse("SCT:asignaciones")
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {
            "docente": self.doc2.pk, "comision": self.com2.pk, "unidad": self.unidad.pk,
            "modalidad": "fija", "turno": "",
        })
        self.assertRedirects(r, url, fetch_redirect_response=False)
        self.assertTrue(AsignacionDocente.objects.filter(docente=self.doc2, comision=self.com2).exists())

    def test_asignacion_duplicada_muestra_el_error(self):
        self.entrar(self.admin)
        r = self.client.post(reverse("SCT:asignaciones"), {
            "docente": self.doc1.pk, "comision": self.com1.pk, "unidad": self.unidad.pk,
            "modalidad": "fija", "turno": "",
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ya existe")
        self.assertEqual(AsignacionDocente.objects.filter(docente=self.doc1).count(), 1)