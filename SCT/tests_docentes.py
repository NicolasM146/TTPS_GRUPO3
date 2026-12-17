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

    def crear_turno_fuera_de_alcance(self):
        catedra = Catedra.objects.create(nombre="Otra materia", codigo="T-OTRA")
        cursada = Cursada.objects.create(catedra=catedra, periodo="2026")
        comision = Comision.objects.create(cursada=cursada, numero=1)
        unidad = Unidad.objects.create(
            cursada=cursada, numero=1, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        actividad = Actividad.objects.create(
            unidad=unidad, tipo=TipoActividad.objects.get(nombre="TP"), nombre="TP ajeno",
        )
        return crear_turno(actividad, self.inicio, "Aula ajena", [comision])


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

    def test_asignacion_multiple_crea_todas_las_combinaciones_y_audita(self):
        unidad_dos = Unidad.objects.create(
            cursada=self.cursada, numero=2, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        asignaciones = doc.asignar_docentes(
            self.admin.usuario, self.doc2.pk, [self.com1.pk, self.com2.pk],
            [self.unidad.pk, unidad_dos.pk], AsignacionDocente.Modalidad.FIJA,
        )
        self.assertEqual(len(asignaciones), 4)
        self.assertEqual(
            {(a.comision_id, a.unidad_id) for a in asignaciones},
            {
                (self.com1.pk, self.unidad.pk), (self.com2.pk, self.unidad.pk),
                (self.com1.pk, unidad_dos.pk), (self.com2.pk, unidad_dos.pk),
            },
        )
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF22").count(), 4)

    def test_asignacion_multiple_rechaza_duplicado_sin_guardar_parcialmente(self):
        self.asignar(docente=self.doc2, comision=self.com2)
        with self.assertRaisesMessage(ValidationError, "ya existen"):
            doc.asignar_docentes(
                self.admin.usuario, self.doc2.pk, [self.com1.pk, self.com2.pk],
                [self.unidad.pk], AsignacionDocente.Modalidad.FIJA,
            )
        self.assertFalse(AsignacionDocente.objects.filter(
            docente=self.doc2, comision=self.com1, unidad=self.unidad,
        ).exists())
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF22").count(), 1)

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
    def test_docente_con_membresia_ve_todos_los_turnos_de_su_catedra(self):
        self.assertEqual(set(doc.turnos_del_docente(self.doc1.usuario)), {self.turno_a, self.turno_b})

    def test_docente_sin_asignaciones_ve_turnos_de_su_catedra(self):
        self.assertEqual(set(doc.turnos_del_docente(self.doc2.usuario)), {self.turno_a, self.turno_b})

    def test_asignacion_puntual_no_reduce_el_alcance_de_la_catedra(self):
        AsignacionDocente.objects.create(
            docente=self.doc2, comision=self.com2, unidad=self.unidad,
            turno=self.turno_b, modalidad="rotativa",
        )
        self.assertEqual(set(doc.turnos_del_docente(self.doc2.usuario)), {self.turno_a, self.turno_b})

    def test_admin_ve_todos(self):
        self.assertEqual(
            set(doc.turnos_del_docente(self.admin.usuario)), {self.turno_a, self.turno_b},
        )

    def test_estudiante_no_accede(self):
        with self.assertRaises(PermissionDenied):
            doc.turnos_del_docente(self.al1.usuario)

    def test_turno_autorizado_rechaza_turno_ajeno(self):
        turno_ajeno = self.crear_turno_fuera_de_alcance()
        with self.assertRaises(Turno.DoesNotExist):
            doc.turno_autorizado(self.doc1.usuario, turno_ajeno.pk)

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
        self.assertEqual(len(self.leer_csv(self.doc1, self.turno_b)), 2)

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
                self.assertEqual(self.client.get(reverse(nombre, args=args)).status_code, 302)

    def test_docente_no_accede_a_asignaciones(self):
        self.entrar(self.doc1)
        self.assertEqual(self.client.get(reverse("SCT:asignaciones")).status_code, 302)
        r = self.client.post(reverse("SCT:asignaciones"), {})
        self.assertEqual(r.status_code, 302)

    def test_listado_muestra_todos_los_turnos_de_sus_catedras(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual({t.pk for t in r.context["pagina"]}, {self.turno_a.pk, self.turno_b.pk})

    def test_listado_inicial_abre_en_el_proximo_turno(self):
        self.entrar(self.admin)
        for dias in range(12):
            crear_turno(
                self.actividad,
                timezone.now() - timedelta(days=30 - dias),
                f"Aula pasada {dias}",
                [self.com1],
            )

        r = self.client.get(reverse("SCT:docente_turnos"))

        self.assertEqual(r.context["pagina"].number, 2)
        self.assertIn(self.turno_a, r.context["pagina"].object_list)
        self.assertIn(self.turno_b, r.context["pagina"].object_list)

    def test_listado_sin_turnos_proximos_abre_en_la_ultima_pagina(self):
        self.entrar(self.admin)
        pasado = timezone.now() - timedelta(days=30)
        Turno.objects.filter(pk__in=[self.turno_a.pk, self.turno_b.pk]).update(
            inicio=pasado,
            fin=pasado + timedelta(hours=2),
        )
        for dias in range(11):
            crear_turno(
                self.actividad,
                pasado - timedelta(days=dias + 1),
                f"Aula pasada {dias}",
                [self.com1],
            )

        r = self.client.get(reverse("SCT:docente_turnos"))

        pagina = r.context["pagina"]
        self.assertEqual(pagina.number, pagina.paginator.num_pages)
        self.assertEqual(pagina.number, 2)

    def test_docente_sin_asignaciones_ve_todos_los_turnos_de_su_catedra(self):
        self.entrar(self.doc2)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["pagina"].paginator.count, 2)

    def test_admin_ve_ambos_turnos(self):
        self.entrar(self.admin)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.context["pagina"].paginator.count, 2)
        self.assertContains(r, "Crear")
        self.assertContains(r, reverse("SCT:docente_turnos_crear"))
        self.assertNotContains(r, "Crear actividad")

    def test_filtro_de_fechas(self):
        self.entrar(self.admin)
        url = reverse("SCT:docente_turnos")
        r = self.client.get(url, {"desde": "2000-01-01", "hasta": "2000-01-02"})
        self.assertEqual(r.context["pagina"].paginator.count, 0)
        r = self.client.get(url, {"desde": "2030-01-02", "hasta": "2030-01-01"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "anterior o igual")

    def test_filtro_de_catedra_y_creacion_requieren_catedra_concreta(self):
        self.entrar(self.doc1)
        url = reverse("SCT:docente_turnos")
        r = self.client.get(url, {"catedra": self.catedra.pk})
        self.assertEqual(r.context["pagina"].paginator.count, 2)
        crear_url = reverse("SCT:docente_turnos_crear")
        r = self.client.get(crear_url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Cátedra")
        self.assertNotContains(r, "Crear actividad")
        r = self.client.get(crear_url, {"catedra": self.catedra.pk})
        self.assertContains(r, "Crear actividad")
        self.assertContains(r, "Crear turno")
        self.assertContains(r, "Crear recuperación")
        self.assertContains(r, "Crear unidad")
        self.assertContains(r, "Crear tipo de actividad")
        self.assertContains(
            r, reverse("SCT:docente_tipo_actividad_nuevo") + f"?catedra={self.catedra.pk}",
        )
        self.assertContains(
            r, reverse("SCT:materia_recurso_nuevo", args=[self.catedra.pk, "unidades"]) + "?desde=turnos",
        )

    def test_filtro_de_unidades_y_tipos_se_acota_por_catedra(self):
        turno_ajeno = self.crear_turno_fuera_de_alcance()
        unidad_ajena = turno_ajeno.actividad.unidad
        unidad_extra = Unidad.objects.create(
            cursada=self.cursada, numero=2,
            fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        tipo_propio = TipoActividad.objects.create(nombre="TdD1")
        Actividad.objects.create(unidad=self.unidad, tipo=tipo_propio, nombre="TdD1 propio")
        tipo_ajeno = TipoActividad.objects.create(nombre="TdD2")
        Actividad.objects.create(unidad=unidad_ajena, tipo=tipo_ajeno, nombre="TdD2 ajeno")

        self.entrar(self.admin)
        url = reverse("SCT:docente_turnos")
        r = self.client.get(url, {"catedra": self.catedra.pk})
        self.assertEqual(r.status_code, 200)
        form = r.context["formulario"]
        self.assertEqual(set(form.fields["unidad"].queryset), {self.unidad, unidad_extra})
        self.assertContains(r, f'data-catedra="{self.catedra.pk}"')
        self.assertContains(
            r, f'value="{tipo_propio.pk}" data-catedras="{self.catedra.pk}" data-unidades="{self.unidad.pk}"',
        )
        self.assertContains(
            r,
            f'value="{tipo_ajeno.pk}" data-catedras="{unidad_ajena.cursada.catedra_id}" '
            f'data-unidades="{unidad_ajena.pk}"',
        )
        self.assertContains(r, "filtros-turnos.js")

        r = self.client.get(url, {"catedra": self.catedra.pk, "unidad": unidad_ajena.pk})
        self.assertFalse(r.context["formulario"].is_valid())
        self.assertIn("unidad", r.context["formulario"].errors)

    def test_docente_crea_actividad_y_turno_desde_turnos(self):
        self.entrar(self.doc1)
        inicio = (self.inicio + timedelta(days=1)).replace(hour=10, minute=0)
        fin = inicio.replace(hour=12)
        crear_actividad = reverse("SCT:docente_turnos_crear") + f"?catedra={self.catedra.pk}"
        r = self.client.get(crear_actividad)
        self.assertEqual(r.status_code, 200)
        actividad_url = reverse(
            "SCT:materia_recurso_nuevo", args=[self.catedra.pk, "actividades"],
        ) + "?desde=turnos"
        self.assertContains(r, actividad_url)
        r = self.client.get(actividad_url)
        self.assertContains(r, 'name="desde" value="turnos"')
        self.assertContains(r, f'href="{crear_actividad}"')
        r = self.client.post(actividad_url, {
            "desde": "turnos", "unidad": self.unidad.pk, "tipo": self.actividad.tipo_id,
            "nombre": "Nueva actividad desde Turnos",
        })
        actividad = Actividad.objects.get(nombre="Nueva actividad desde Turnos")
        self.assertRedirects(
            r, crear_actividad,
            fetch_redirect_response=False,
        )

        r = self.client.get(crear_actividad)
        turno_url = reverse("SCT:materia_recurso_nuevo", args=[self.catedra.pk, "turnos"]) + "?desde=turnos"
        self.assertContains(r, turno_url)
        r = self.client.post(turno_url, {
            "desde": "turnos", "actividad": actividad.pk,
            "dia": inicio.strftime("%Y-%m-%d"),
            "hora_inicio": inicio.strftime("%H:%M"),
            "hora_fin": fin.strftime("%H:%M"), "aula": "Aula nueva",
            "capacidad": 30, "comisiones": [self.com1.pk],
        })
        self.assertRedirects(r, crear_actividad, fetch_redirect_response=False)
        self.assertTrue(Turno.objects.filter(actividad=actividad, aula="Aula nueva").exists())

        recup_url = reverse("SCT:materia_recuperacion_nuevo", args=[self.catedra.pk]) + "?desde=turnos"
        r = self.client.post(recup_url, {
            "desde": "turnos", "actividad": actividad.pk,
            "dia": (inicio + timedelta(days=1)).strftime("%Y-%m-%d"),
            "hora_inicio": inicio.strftime("%H:%M"),
            "hora_fin": fin.strftime("%H:%M"), "aula": "Aula recup",
            "capacidad": 10, "comisiones": [self.com1.pk],
        })
        self.assertRedirects(r, crear_actividad, fetch_redirect_response=False)
        self.assertTrue(Turno.objects.filter(actividad=actividad, aula="Aula recup", es_recuperacion=True).exists())

        unidad_url = reverse("SCT:materia_recurso_nuevo", args=[self.catedra.pk, "unidades"]) + "?desde=turnos"
        r = self.client.post(unidad_url, {
            "desde": "turnos", "cursada": self.cursada.pk, "numero": 99,
            "fecha_inicio": (inicio + timedelta(days=30)).strftime("%Y-%m-%d"),
            "fecha_fin": (inicio + timedelta(days=40)).strftime("%Y-%m-%d"),
        })
        self.assertRedirects(r, crear_actividad, fetch_redirect_response=False)

    def test_admin_puede_crear_tipo_de_actividad_desde_actividad(self):
        self.entrar(self.admin)
        url_actividad = reverse("SCT:materia_recurso_nuevo", args=[self.catedra.pk, "actividades"])
        r = self.client.get(url_actividad)
        self.assertContains(r, "Crear tipo de actividad")
        url_tipo = reverse("SCT:docente_tipo_actividad_nuevo") + f"?catedra={self.catedra.pk}"
        self.assertContains(r, url_tipo)
        url_crear = reverse("SCT:docente_turnos_crear")
        r = self.client.get(url_tipo)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "formulario-gestion--ancho")
        self.assertContains(r, "campos-creacion")
        r = self.client.post(url_tipo, {
            "desde": "turnos", "catedra": self.catedra.pk,
            "nombre": "Seminario", "descripcion": "Actividad especial",
        })
        self.assertRedirects(
            r, f"{url_crear}?catedra={self.catedra.pk}", fetch_redirect_response=False,
        )
        self.assertTrue(TipoActividad.objects.filter(nombre="Seminario").exists())

    def test_admin_ve_el_acceso_a_crear_tipo_solo_en_actividades(self):
        self.entrar(self.admin)
        esperado = reverse("SCT:docente_tipo_actividad_nuevo") + f"?catedra={self.catedra.pk}"
        for recurso in ("unidades", "actividades", "turnos"):
            with self.subTest(recurso=recurso):
                respuesta = self.client.get(
                    reverse("SCT:materia_recurso_nuevo", args=[self.catedra.pk, recurso]),
                )
                if recurso == "actividades":
                    self.assertContains(respuesta, "Crear tipo de actividad")
                    self.assertContains(respuesta, esperado)
                else:
                    self.assertNotContains(respuesta, "Crear tipo de actividad")

    def test_docente_ve_el_acceso_a_crear_tipo_solo_en_actividades(self):
        self.entrar(self.doc1)
        for recurso in ("unidades", "actividades", "turnos"):
            with self.subTest(recurso=recurso):
                respuesta = self.client.get(
                    reverse("SCT:materia_recurso_nuevo", args=[self.catedra.pk, recurso]),
                )
                if recurso == "actividades":
                    self.assertContains(respuesta, "Crear tipo de actividad")
                else:
                    self.assertNotContains(respuesta, "Crear tipo de actividad")

    def test_docente_no_puede_crear_tipo_de_actividad_sin_catedra(self):
        self.entrar(self.doc1)
        url = reverse("SCT:docente_tipo_actividad_nuevo")
        respuesta = self.client.get(url)
        self.assertRedirects(respuesta, reverse("SCT:padron"), fetch_redirect_response=False)

    def test_turno_no_editable_muestra_motivo_sin_ir_a_la_edicion(self):
        self.entrar(self.doc1)
        self.turno_b.inicio = timezone.now() - timedelta(hours=2)
        self.turno_b.fin = timezone.now() - timedelta(hours=1)
        self.turno_b.save(update_fields=["inicio", "fin"])
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertContains(r, "boton--edicion-bloqueada")
        self.assertContains(r, "data-motivo-edicion")
        self.assertContains(r, "El turno ya comenzó o finalizó; no se puede editar.")
        url_bloqueado = reverse(
            "SCT:materia_recurso_editar", args=[self.catedra.pk, "turnos", self.turno_b.pk],
        ) + "?volver=listado"
        self.assertNotContains(r, url_bloqueado)
        url_editable = reverse(
            "SCT:materia_recurso_editar", args=[self.catedra.pk, "turnos", self.turno_a.pk],
        ) + "?volver=listado"
        self.assertContains(r, url_editable)
        self.assertContains(r, "motivo-edicion.js")

    def test_docente_no_lista_ni_crea_en_catedra_ajena(self):
        turno_ajeno = self.crear_turno_fuera_de_alcance()
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(r.context["pagina"].paginator.count, 2)
        self.assertNotContains(r, "TP ajeno")
        self.assertEqual(
            self.client.get(reverse("SCT:docente_turno", args=[turno_ajeno.pk])).status_code,
            404,
        )
        catedra_ajena = turno_ajeno.actividad.unidad.cursada.catedra_id
        for recurso in ("actividades", "turnos"):
            with self.subTest(recurso=recurso):
                self.assertEqual(
                    self.client.get(
                        reverse("SCT:materia_recurso_nuevo", args=[catedra_ajena, recurso]),
                    ).status_code,
                    404,
                )

    def test_listados_y_selectores_docentes_se_limitan_a_sus_catedras(self):
        turno_ajeno = self.crear_turno_fuera_de_alcance()
        comision_ajena = turno_ajeno.comisiones.get()
        alumno_ajeno = crear_perfil("alumno_ajeno", "alumno", "Eva", "Ajena", "90004/1")
        inscripcion_ajena = Inscripcion.objects.create(
            alumno=alumno_ajeno, cursada=comision_ajena.cursada, comision=comision_ajena,
        )
        destino_ajeno = crear_turno(
            turno_ajeno.actividad, self.inicio + timedelta(days=1),
            "Otra aula ajena", [comision_ajena],
        )
        crear_sct(inscripcion_ajena, turno_ajeno, destino_ajeno)
        self.entrar(self.doc1)

        materias = self.client.get(reverse("SCT:materias"))
        self.assertContains(materias, self.catedra.nombre)
        self.assertNotContains(materias, "Otra materia")

        padron = self.client.get(reverse("SCT:padron"))
        self.assertContains(padron, "Alfa")
        self.assertNotContains(padron, "Ajena")
        self.assertEqual(
            set(padron.context["formulario"].fields["catedras"].queryset.values_list("pk", flat=True)),
            {self.catedra.pk},
        )

        turnos = self.client.get(reverse("SCT:docente_turnos"))
        self.assertEqual(
            {turno.pk for turno in turnos.context["pagina"]},
            {self.turno_a.pk, self.turno_b.pk},
        )
        self.assertEqual(
            set(turnos.context["formulario"].fields["catedra"].queryset.values_list("pk", flat=True)),
            {self.catedra.pk},
        )

        selector_creacion = self.client.get(reverse("SCT:docente_turnos_crear"))
        self.assertContains(selector_creacion, self.catedra.nombre)
        self.assertNotContains(selector_creacion, "Otra materia")
        cambios = self.client.get(reverse("SCT:docente_cambios"))
        self.assertNotContains(cambios, "Ajena")
        self.assertContains(cambios, "cambios-encabezado")
        self.assertContains(cambios, "cambios-encabezado__accion")
        excepcional = self.client.get(reverse("SCT:docente_excepcional"))
        self.assertNotContains(excepcional, "Otra materia")
        self.assertTrue(all(
            turno.actividad.unidad.cursada.catedra_id == self.catedra.pk
            for turno in excepcional.context["formulario"].fields["turno"].queryset
        ))

    def test_detalle_propio_y_ajeno(self):
        self.entrar(self.doc1)
        r = self.client.get(reverse("SCT:docente_turno", args=[self.turno_a.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Alfa")
        r = self.client.get(reverse("SCT:docente_turno", args=[self.turno_b.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Gamma")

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
        turno_ajeno = self.crear_turno_fuera_de_alcance()
        r = self.client.get(reverse("SCT:docente_exportar", args=[turno_ajeno.pk]))
        self.assertEqual(r.status_code, 404)

    def test_exportar_solo_acepta_get(self):
        self.entrar(self.doc1)
        r = self.client.post(reverse("SCT:docente_exportar", args=[self.turno_a.pk]))
        self.assertEqual(r.status_code, 405)

    def datos_filas(self, docente, filas):
        """Arma el POST del formulario por filas.

        Cada fila es (comisión/es, unidad/es, modalidad, turno): comisión y unidad pueden
        ser un objeto o una lista de objetos.
        """
        datos = {
            "docente": docente.pk, "filas-TOTAL_FORMS": len(filas), "filas-INITIAL_FORMS": 0,
            "filas-MIN_NUM_FORMS": 1, "filas-MAX_NUM_FORMS": 1000,
        }
        for i, (comisiones, unidades, modalidad, turno) in enumerate(filas):
            comisiones = comisiones if isinstance(comisiones, (list, tuple)) else [comisiones]
            unidades = unidades if isinstance(unidades, (list, tuple)) else [unidades]
            datos.update({
                f"filas-{i}-catedra": comisiones[0].cursada.catedra_id,
                f"filas-{i}-comision": [c.pk for c in comisiones],
                f"filas-{i}-unidad": [u.pk for u in unidades],
                f"filas-{i}-modalidad": modalidad, f"filas-{i}-turno": turno.pk if turno else "",
            })
        return datos

    def test_pantalla_filtra_comisiones_unidades_y_turnos_por_materia(self):
        self.entrar(self.admin)
        otro_turno = self.crear_turno_fuera_de_alcance()
        otra = otro_turno.actividad.unidad.cursada.catedra
        r = self.client.get(reverse("SCT:asignaciones"))
        self.assertEqual(r.status_code, 200)
        # Cada opción lleva la materia a la que pertenece para que el navegador filtre.
        self.assertContains(r, f'data-catedra="{self.catedra.pk}"')
        self.assertContains(r, f'data-catedra="{otra.pk}"')
        self.assertContains(r, f'data-unidad="{self.unidad.pk}"')
        self.assertContains(r, "filas-0-catedra")
        self.assertContains(r, "data-agregar-fila")
        self.assertContains(r, "Fija")
        self.assertContains(r, "Rotativa")

    def test_admin_crea_asignacion_desde_la_pantalla(self):
        self.entrar(self.admin)
        url = reverse("SCT:asignaciones")
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, self.datos_filas(self.doc2, [(self.com2, self.unidad, "fija", None)]))
        self.assertRedirects(r, url, fetch_redirect_response=False)
        self.assertTrue(AsignacionDocente.objects.filter(docente=self.doc2, comision=self.com2).exists())

    def test_asignacion_duplicada_muestra_el_error(self):
        self.entrar(self.admin)
        r = self.client.post(
            reverse("SCT:asignaciones"),
            self.datos_filas(self.doc1, [(self.com1, self.unidad, "fija", None)]),
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ya existe")
        self.assertIn("ya existe", " ".join(r.context["filas"].forms[0].non_field_errors()))
        self.assertEqual(AsignacionDocente.objects.filter(docente=self.doc1).count(), 1)

    def test_formulario_asigna_varias_filas(self):
        self.entrar(self.admin)
        unidad_dos = Unidad.objects.create(
            cursada=self.cursada, numero=2, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        respuesta = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            (self.com1, self.unidad, "fija", None),
            (self.com2, unidad_dos, "fija", None),
            (self.com2, self.unidad, "rotativa", self.turno_b),
        ]))
        self.assertRedirects(respuesta, reverse("SCT:asignaciones"))
        self.assertEqual(AsignacionDocente.objects.filter(docente=self.doc2).count(), 3)
        rotativa = AsignacionDocente.objects.get(docente=self.doc2, modalidad="rotativa")
        self.assertEqual(rotativa.turno, self.turno_b)
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF22").count(), 3)

    def test_una_fila_invalida_no_guarda_ninguna(self):
        self.entrar(self.admin)
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            (self.com2, self.unidad, "fija", None),
            (self.com1, self.unidad, "fija", None),
            (self.com1, self.unidad, "fija", None),
        ]))
        self.assertEqual(r.status_code, 200)
        formularios = r.context["filas"].forms
        self.assertFalse(formularios[0].errors)
        self.assertFalse(formularios[1].errors)
        self.assertIn("ya existe", " ".join(formularios[2].non_field_errors()))
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())

    def test_rotativa_exige_turno_y_fija_no_lo_admite(self):
        self.entrar(self.admin)
        url = reverse("SCT:asignaciones")
        sin_turno = self.client.post(url, self.datos_filas(self.doc2, [(self.com2, self.unidad, "rotativa", None)]))
        self.assertEqual(sin_turno.status_code, 200)
        self.assertContains(sin_turno, "requiere elegir un turno")
        fija_con_turno = self.client.post(url, self.datos_filas(self.doc2, [(self.com2, self.unidad, "fija", self.turno_b)]))
        self.assertEqual(fija_con_turno.status_code, 200)
        self.assertContains(fija_con_turno, "dejá el turno vacío")
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())

    def test_turno_de_otra_comision_o_materia_se_rechaza(self):
        self.entrar(self.admin)
        url = reverse("SCT:asignaciones")
        r = self.client.post(url, self.datos_filas(self.doc2, [(self.com2, self.unidad, "rotativa", self.turno_a)]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no está habilitada para ese turno")
        ajeno = self.crear_turno_fuera_de_alcance()
        datos = self.datos_filas(self.doc2, [(self.com2, self.unidad, "rotativa", ajeno)])
        r = self.client.post(url, datos)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no corresponde a la unidad elegida")
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())

    def test_comision_de_otra_materia_se_rechaza_aunque_el_navegador_no_filtre(self):
        self.entrar(self.admin)
        ajeno = self.crear_turno_fuera_de_alcance()
        otra_comision = ajeno.comisiones.first()
        datos = self.datos_filas(self.doc2, [(self.com2, self.unidad, "fija", None)])
        datos["filas-0-comision"] = otra_comision.pk
        r = self.client.post(reverse("SCT:asignaciones"), datos)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no pertenece a la materia elegida")
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())

    def test_fila_vacia_extra_se_ignora(self):
        self.entrar(self.admin)
        datos = self.datos_filas(self.doc2, [(self.com2, self.unidad, "fija", None)])
        datos.update({
            "filas-TOTAL_FORMS": 2, "filas-1-catedra": "", "filas-1-comision": "",
            "filas-1-unidad": "", "filas-1-modalidad": "fija", "filas-1-turno": "",
        })
        r = self.client.post(reverse("SCT:asignaciones"), datos)
        self.assertRedirects(r, reverse("SCT:asignaciones"), fetch_redirect_response=False)
        self.assertEqual(AsignacionDocente.objects.filter(docente=self.doc2).count(), 1)

    def test_docente_ajeno_a_la_materia_explica_como_resolverlo_y_sin_duplicar(self):
        self.entrar(self.admin)
        sin_membresia = crear_perfil("doc3", "docente", "Ema", "Docente3")
        r = self.client.post(
            reverse("SCT:asignaciones"),
            self.datos_filas(sin_membresia, [(self.com2, self.unidad, "fija", None)]),
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no pertenece a la materia")
        self.assertContains(r, "Cátedras del docente")
        self.assertEqual(r.content.decode().count("no pertenece a la materia"), 1)
        self.assertFalse(AsignacionDocente.objects.filter(docente=sin_membresia).exists())

    def test_docentes_indican_las_materias_en_las_que_estan_de_alta(self):
        self.entrar(self.admin)
        sin_membresia = crear_perfil("doc4", "docente", "Fer", "Docente4")
        r = self.client.get(reverse("SCT:asignaciones"))
        html = r.content.decode()
        self.assertIn(f'value="{self.doc1.pk}"', html)
        self.assertIn(f'data-catedras="{self.catedra.pk}"', html)
        # El docente sin membresías no lleva materias: la pantalla le avisa y no ofrece ninguna.
        self.assertNotIn(f'value="{sin_membresia.pk}" data-catedras', html)
        self.assertContains(r, "data-aviso-docente")
    def test_cada_fila_con_error_muestra_su_mensaje_en_orden(self):
        self.entrar(self.admin)
        ajeno = self.crear_turno_fuera_de_alcance()
        otra_catedra = ajeno.actividad.unidad.cursada.catedra
        otra_comision = ajeno.comisiones.first()
        otra_unidad = ajeno.actividad.unidad
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            (self.com2, self.unidad, "fija", None),
            (otra_comision, otra_unidad, "fija", None),
            (self.com1, self.unidad, "fija", None),
            (self.com1, self.unidad, "fija", None),
        ]))
        self.assertEqual(r.status_code, 200)
        f = r.context["filas"].forms
        self.assertFalse(f[0].errors)
        self.assertIn(otra_catedra.nombre, " ".join(f[1].errors["catedra"]))
        self.assertFalse(f[2].errors)
        self.assertIn("ya existe", " ".join(f[3].non_field_errors()))
        # Los mensajes salen dentro de cada fila, en orden, y no se guardó nada.
        html = r.content.decode()
        self.assertLess(html.index(otra_catedra.nombre + "»"), html.index("ya existe"))
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())

    def test_ante_un_error_solo_se_vacia_lo_implicado(self):
        import re
        self.entrar(self.admin)
        ajeno = self.crear_turno_fuera_de_alcance()
        otra_comision = ajeno.comisiones.first()
        otra_unidad = ajeno.actividad.unidad
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            (self.com2, self.unidad, "fija", None),
            (otra_comision, otra_unidad, "fija", None),
        ]))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()

        def elegida(valor):
            return re.search(r'<option value="%s"[^>]*\sselected' % valor, html) is not None

        def marcada(nombre, valor):
            return re.search(
                r'<input[^>]*name="%s"[^>]*value="%s"[^>]*\schecked' % (nombre, valor), html,
            ) is not None

        # Fila 1 intacta; fila 2 sin comisión ni unidad (dependen de la materia errónea).
        self.assertTrue(marcada("filas-0-comision", self.com2.pk))
        self.assertTrue(marcada("filas-0-unidad", self.unidad.pk))
        self.assertFalse(marcada("filas-1-comision", otra_comision.pk))
        datos = r.context["filas"].forms[1].data
        self.assertEqual(datos["filas-1-comision"], "")
        self.assertEqual(datos["filas-1-unidad"], "")
        self.assertEqual(datos["filas-1-catedra"], "")
        self.assertEqual(r.context["filas"].forms[0].data["filas-0-comision"], str(self.com2.pk))
        # El docente elegido se conserva.
        self.assertTrue(elegida(self.doc2.pk))

    def test_una_fila_con_varias_comisiones_y_unidades_crea_todas_las_combinaciones(self):
        self.entrar(self.admin)
        unidad_dos = Unidad.objects.create(
            cursada=self.cursada, numero=2, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            ([self.com1, self.com2], [self.unidad, unidad_dos], "fija", None),
        ]))
        self.assertRedirects(r, reverse("SCT:asignaciones"))
        creadas = AsignacionDocente.objects.filter(docente=self.doc2)
        self.assertEqual(creadas.count(), 4)
        self.assertEqual(
            {(a.comision_id, a.unidad_id) for a in creadas},
            {(c.pk, u.pk) for c in (self.com1, self.com2) for u in (self.unidad, unidad_dos)},
        )
        self.assertEqual(EventoAuditoria.objects.filter(operacion="RF22").count(), 4)

    def test_una_fila_rotativa_admite_varias_comisiones_del_mismo_turno(self):
        self.entrar(self.admin)
        turno_con_ambas = crear_turno(self.actividad, self.inicio, "Aula C", [self.com1, self.com2])
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            ([self.com1, self.com2], self.unidad, "rotativa", turno_con_ambas),
        ]))
        self.assertRedirects(r, reverse("SCT:asignaciones"))
        creadas = AsignacionDocente.objects.filter(docente=self.doc2, modalidad="rotativa")
        self.assertEqual(creadas.count(), 2)
        self.assertEqual({a.comision_id for a in creadas}, {self.com1.pk, self.com2.pk})
        self.assertEqual({a.turno_id for a in creadas}, {turno_con_ambas.pk})

    def test_una_fila_rotativa_solo_admite_una_unidad(self):
        self.entrar(self.admin)
        unidad_dos = Unidad.objects.create(
            cursada=self.cursada, numero=2, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            (self.com2, [self.unidad, unidad_dos], "rotativa", self.turno_b),
        ]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "una sola unidad")
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())

    def test_una_fila_rotativa_rechaza_comisiones_no_habilitadas_en_el_turno(self):
        self.entrar(self.admin)
        r = self.client.post(reverse("SCT:asignaciones"), self.datos_filas(self.doc2, [
            ([self.com1, self.com2], self.unidad, "rotativa", self.turno_b),
        ]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no está habilitada para ese turno")
        self.assertFalse(AsignacionDocente.objects.filter(docente=self.doc2).exists())
