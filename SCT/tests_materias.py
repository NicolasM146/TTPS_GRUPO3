from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Catedra, Comision, Cursada, EventoAuditoria, Inscripcion, MembresiaDocente, PerfilUsuario,
)


class MateriasTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user("admin_mat", "admin_mat@example.com", "Clave123!")
        self.p_admin = PerfilUsuario.objects.create(
            usuario=self.admin, rol=PerfilUsuario.Rol.ADMIN, correo="admin_mat@example.com",
        )
        self.docente = User.objects.create_user("doc_mat", "doc_mat@example.com", "Clave123!")
        self.p_docente = PerfilUsuario.objects.create(
            usuario=self.docente, rol=PerfilUsuario.Rol.DOCENTE, correo="doc_mat@example.com",
        )
        self.alumno = User.objects.create_user("alu_mat", "alu_mat@example.com", "Clave123!")
        self.p_alumno = PerfilUsuario.objects.create(
            usuario=self.alumno, rol=PerfilUsuario.Rol.ALUMNO, correo="alu_mat@example.com", legajo="99001/1",
        )
        self.catedra1 = Catedra.objects.create(
            nombre="Fisiología", codigo="FFB-01",
            anticipacion_minutos=60, dias_apertura=7, limite_sct_por_defecto=5,
        )
        self.catedra2 = Catedra.objects.create(
            nombre="Histología", codigo="HIS-01",
            anticipacion_minutos=120, dias_apertura=10, limite_sct_por_defecto=3,
        )
        MembresiaDocente.objects.create(docente=self.p_docente, catedra=self.catedra1)

    def test_permisos_y_listado_de_materias(self):
        url = reverse("SCT:materias")
        self.client.force_login(self.alumno)
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.docente)
        r_doc = self.client.get(url)
        self.assertEqual(r_doc.status_code, 200)
        self.assertContains(r_doc, "Fisiología")
        self.assertNotContains(r_doc, "Histología")

        self.client.force_login(self.admin)
        r_adm = self.client.get(url)
        self.assertEqual(r_adm.status_code, 200)
        self.assertContains(r_adm, "Fisiología")
        self.assertContains(r_adm, "Histología")

    def test_crear_y_editar_materia(self):
        self.client.force_login(self.docente)
        self.assertEqual(self.client.get(reverse("SCT:crear_materia")).status_code, 302)

        self.client.force_login(self.admin)
        r = self.client.post(reverse("SCT:crear_materia"), {
            "nombre": "Biofísica",
            "codigo": "BIO-01",
            "anticipacion_minutos": 90,
            "dias_apertura": 5,
            "limite_sct_por_defecto": 4,
        }, follow=True)
        self.assertRedirects(r, reverse("SCT:materias"))
        anio_actual = str(timezone.localdate().year)
        self.assertContains(r, f"Se creó la cursada {anio_actual}.")
        creada = Catedra.objects.get(codigo="BIO-01")
        cursada = Cursada.objects.get(catedra=creada, periodo=anio_actual)
        self.assertTrue(
            EventoAuditoria.objects.filter(operacion="crear_catedra", entidad_id=creada.pk).exists()
        )
        self.assertTrue(
            EventoAuditoria.objects.filter(
                operacion="alta_academica", entidad="cursada", entidad_id=cursada.pk, catedra=creada,
            ).exists()
        )

        self.client.force_login(self.docente)
        r_edit = self.client.post(reverse("SCT:editar_materia", args=[self.catedra1.pk]), {
            "nombre": "Fisiología Actualizada",
            "codigo": "FFB-01",
            "anticipacion_minutos": 45,
            "dias_apertura": 7,
            "limite_sct_por_defecto": 6,
        })
        self.assertRedirects(r_edit, reverse("SCT:materias"))
        self.catedra1.refresh_from_db()
        self.assertEqual(self.catedra1.nombre, "Fisiología Actualizada")
        self.assertEqual(
            self.client.get(reverse("SCT:editar_materia", args=[self.catedra2.pk])).status_code, 404,
        )

    def test_eliminar_materia_bloquea_con_alumnos_y_elimina_vacia(self):
        cursada = Cursada.objects.create(catedra=self.catedra1, periodo="2026")
        comision = Comision.objects.create(cursada=cursada, numero=1)
        Inscripcion.objects.create(alumno=self.p_alumno, cursada=cursada, comision=comision)

        self.client.force_login(self.docente)
        self.assertEqual(
            self.client.post(reverse("SCT:eliminar_materia", args=[self.catedra1.pk])).status_code, 302,
        )

        self.client.force_login(self.admin)
        r_bloqueada = self.client.post(reverse("SCT:eliminar_materia", args=[self.catedra1.pk]))
        self.assertEqual(r_bloqueada.status_code, 200)
        self.assertContains(r_bloqueada, "tiene alumnos inscriptos")
        self.assertTrue(Catedra.objects.filter(pk=self.catedra1.pk).exists())

        cat2_id = self.catedra2.pk
        r_ok = self.client.post(reverse("SCT:eliminar_materia", args=[cat2_id]))
        self.assertRedirects(r_ok, reverse("SCT:materias"))
        self.assertFalse(Catedra.objects.filter(pk=cat2_id).exists())
        self.assertTrue(
            EventoAuditoria.objects.filter(operacion="eliminar_catedra", entidad_id=cat2_id).exists()
        )

    def test_eliminar_materia_con_cursadas_vacias_y_bloquear_con_comision(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("SCT:crear_materia"), {
            "nombre": "Embriología",
            "codigo": "EMB-01",
            "anticipacion_minutos": 60,
            "dias_apertura": 7,
            "limite_sct_por_defecto": 4,
        })
        creada = Catedra.objects.get(codigo="EMB-01")
        Cursada.objects.create(catedra=creada, periodo="2027")
        creada_id = creada.pk

        r_ok = self.client.post(reverse("SCT:eliminar_materia", args=[creada_id]))
        self.assertRedirects(r_ok, reverse("SCT:materias"))
        self.assertFalse(Catedra.objects.filter(pk=creada_id).exists())
        self.assertFalse(Cursada.objects.filter(catedra_id=creada_id).exists())
        self.assertEqual(EventoAuditoria.objects.filter(catedra_id=creada_id).count(), 2)
        self.assertTrue(
            EventoAuditoria.objects.filter(operacion="eliminar_catedra", entidad_id=creada_id).exists()
        )
        self.assertEqual(self.client.get(reverse("SCT:auditoria")).status_code, 200)

        # Si alguna cursada tiene comisiones o registros asociados, bloquea sin borrar las vacías.
        c_con_datos = Catedra.objects.create(nombre="Genética", codigo="GEN-01")
        cursada_vacia = Cursada.objects.create(catedra=c_con_datos, periodo="2026")
        cursada_con_com = Cursada.objects.create(catedra=c_con_datos, periodo="2027")
        Comision.objects.create(cursada=cursada_con_com, numero=1)
        r_bloqueada = self.client.post(reverse("SCT:eliminar_materia", args=[c_con_datos.pk]))
        self.assertEqual(r_bloqueada.status_code, 200)
        self.assertContains(r_bloqueada, "registros académicos asociados")
        self.assertTrue(Catedra.objects.filter(pk=c_con_datos.pk).exists())
        self.assertTrue(Cursada.objects.filter(pk=cursada_vacia.pk).exists())


class DetalleMateriaTests(TestCase):
    """RF09: detalle de materia y gestión de actividades."""

    def setUp(self):
        from datetime import date, timedelta
        from django.utils import timezone
        from SCT.models import TipoActividad

        User = get_user_model()
        self.admin = User.objects.create_user("adm9", "adm9@example.com", "Clave123!")
        PerfilUsuario.objects.create(usuario=self.admin, rol=PerfilUsuario.Rol.ADMIN, correo="adm9@example.com")
        self.doc = User.objects.create_user("doc9", "doc9@example.com", "Clave123!")
        self.p_doc = PerfilUsuario.objects.create(usuario=self.doc, rol=PerfilUsuario.Rol.DOCENTE, correo="doc9@example.com")
        self.otro_doc = User.objects.create_user("doc9b", "doc9b@example.com", "Clave123!")
        self.p_otro = PerfilUsuario.objects.create(usuario=self.otro_doc, rol=PerfilUsuario.Rol.DOCENTE, correo="doc9b@example.com")
        self.alu = User.objects.create_user("alu9", "alu9@example.com", "Clave123!")
        PerfilUsuario.objects.create(usuario=self.alu, rol=PerfilUsuario.Rol.ALUMNO, correo="alu9@example.com", legajo="99009/1")

        self.cat = Catedra.objects.create(
            nombre="Fisiología", codigo="F9", anticipacion_minutos=60, dias_apertura=7, limite_sct_por_defecto=5,
        )
        self.cat_ajena = Catedra.objects.create(
            nombre="Histología", codigo="H9", anticipacion_minutos=60, dias_apertura=7, limite_sct_por_defecto=5,
        )
        MembresiaDocente.objects.create(docente=self.p_doc, catedra=self.cat)
        MembresiaDocente.objects.create(docente=self.p_otro, catedra=self.cat_ajena)
        self.cursada = Cursada.objects.create(catedra=self.cat, periodo="2026")
        self.comision = Comision.objects.create(cursada=self.cursada, numero=1)
        hoy = date.today()
        from SCT.models import Unidad
        self.unidad = Unidad.objects.create(
            cursada=self.cursada, numero=1, fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=60),
        )
        self.tipo = TipoActividad.objects.create(nombre="TP9")
        self.inicio = timezone.localtime(timezone.now() + timedelta(days=10)).replace(hour=10, minute=0, second=0, microsecond=0)

    def test_detalle_permisos_y_alcance(self):
        url = reverse("SCT:materia_detalle", args=[self.cat.pk])
        self.client.force_login(self.alu)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.otro_doc)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.doc)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Cursada 2026")
        self.assertNotContains(r, "Nueva cursada")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Nueva cursada")

    def test_rf91_registrar_actividad_y_turno_con_auditoria(self):
        from SCT.models import Actividad, Turno
        self.client.force_login(self.doc)
        r = self.client.post(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "actividades"]), {
            "unidad": self.unidad.pk, "tipo": self.tipo.pk, "nombre": "TP 1",
        })
        actividad = Actividad.objects.get(nombre="TP 1")
        self.assertRedirects(r, reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#actividad-{actividad.pk}", fetch_redirect_response=False)
        self.assertTrue(EventoAuditoria.objects.filter(operacion="RF09.1", entidad_id=actividad.pk, entidad="actividad").exists())

        r = self.client.post(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "turnos"]), {
            "actividad": actividad.pk,
            "dia": self.inicio.strftime("%Y-%m-%d"),
            "hora_inicio": self.inicio.strftime("%H:%M"),
            "hora_fin": self.inicio.replace(hour=12).strftime("%H:%M"),
            "aula": "Aula 1", "capacidad": 30, "comisiones": [self.comision.pk],
        })
        self.assertRedirects(r, reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#actividad-{actividad.pk}", fetch_redirect_response=False)
        self.assertEqual(Turno.objects.filter(actividad=actividad).count(), 1)

    def test_rf93_modificar_actividad(self):
        from SCT.models import Actividad
        actividad = Actividad.objects.create(unidad=self.unidad, tipo=self.tipo, nombre="TP viejo")
        self.client.force_login(self.doc)
        r = self.client.post(
            reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "actividades", actividad.pk]),
            {"unidad": self.unidad.pk, "tipo": self.tipo.pk, "nombre": "TP nuevo"},
        )
        self.assertRedirects(r, reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#actividad-{actividad.pk}", fetch_redirect_response=False)
        actividad.refresh_from_db()
        self.assertEqual(actividad.nombre, "TP nuevo")
        self.assertTrue(EventoAuditoria.objects.filter(operacion="RF09.3", entidad_id=actividad.pk).exists())

    def test_rf92_eliminar_actividad_baja_logica(self):
        from SCT.models import Actividad
        actividad = Actividad.objects.create(unidad=self.unidad, tipo=self.tipo, nombre="TP borrar")
        url = reverse("SCT:materia_actividad_eliminar", args=[self.cat.pk, actividad.pk])
        self.client.force_login(self.otro_doc)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.doc)
        self.assertRedirects(self.client.post(url), reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#unidad-{self.unidad.pk}", fetch_redirect_response=False)
        actividad.refresh_from_db()
        self.assertEqual(actividad.estado, "cancelado")
        self.assertTrue(EventoAuditoria.objects.filter(operacion="RF09.2", entidad_id=actividad.pk).exists())

    def test_docente_no_gestiona_cursadas_ni_comisiones(self):
        self.client.force_login(self.doc)
        for recurso in ("cursadas", "comisiones"):
            r = self.client.get(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, recurso]))
            self.assertEqual(r.status_code, 302)
        self.client.force_login(self.admin)
        r = self.client.post(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "comisiones"]), {
            "cursada": self.cursada.pk, "numero": 2,
        })
        self.assertRedirects(r, reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#cursada-{self.cursada.pk}", fetch_redirect_response=False)
        self.assertTrue(Comision.objects.filter(cursada=self.cursada, numero=2).exists())

    def test_comision_rechaza_numero_no_positivo(self):
        self.client.force_login(self.admin)
        url = reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "comisiones"])
        form_get = self.client.get(url)
        self.assertContains(form_get, 'min="1"')
        self.assertContains(form_get, 'step="1"')
        for numero in (0, -1, "1.5", "abc", "99999999999999999999"):
            with self.subTest(numero=numero):
                r = self.client.post(url, {"cursada": self.cursada.pk, "numero": numero})
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.context["formulario"].errors.get("numero"))
        self.assertEqual(Comision.objects.filter(cursada=self.cursada).count(), 1)
        r = self.client.post(url, {"cursada": self.cursada.pk, "numero": 2})
        self.assertEqual(r.status_code, 302)
        creada = Comision.objects.get(cursada=self.cursada, numero=2)

        url_editar = reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "comisiones", creada.pk])
        for numero in (0, -2, "2.5"):
            with self.subTest(editar_numero=numero):
                r = self.client.post(url_editar, {"cursada": self.cursada.pk, "numero": numero})
                self.assertEqual(r.status_code, 200)
                self.assertContains(r, "número entero positivo")
        creada.refresh_from_db()
        self.assertEqual(creada.numero, 2)

        invalida = Comision(cursada=self.cursada, numero=0)
        with self.assertRaises(ValidationError):
            invalida.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Comision.objects.create(cursada=self.cursada, numero=0)

    def test_recurso_invalido_y_materia_ajena(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "usuarios"])).status_code, 404,
        )
        otra = Cursada.objects.create(catedra=self.cat_ajena, periodo="2026")
        self.assertEqual(
            self.client.get(reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "cursadas", otra.pk])).status_code, 404,
        )

    def test_formularios_no_piden_elegir_la_materia_ni_el_padre(self):
        from SCT.models import Actividad
        actividad = Actividad.objects.create(unidad=self.unidad, tipo=self.tipo, nombre="TP ctx")
        self.client.force_login(self.admin)

        r = self.client.get(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "cursadas"]))
        self.assertNotContains(r, '<select name="catedra"')
        self.assertContains(r, 'name="catedra"')
        self.assertContains(r, 'type="hidden"')

        r = self.client.get(
            reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "turnos"]) + f"?actividad={actividad.pk}",
        )
        self.assertNotContains(r, '<select name="actividad"')
        self.assertContains(r, "TP ctx")

        # Con una sola cursada, comisiones y unidades la toman sola.
        for recurso in ("comisiones", "unidades"):
            r = self.client.get(reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, recurso]))
            self.assertNotContains(r, '<select name="cursada"')

        # Editar tampoco permite cambiar el padre.
        r = self.client.get(
            reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "actividades", actividad.pk]),
        )
        self.assertNotContains(r, '<select name="unidad"')

    def test_crear_cursada_en_la_materia_actual_sin_elegirla(self):
        self.client.force_login(self.admin)
        r = self.client.post(
            reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "cursadas"]), {"periodo": "2027"},
        )
        nueva = Cursada.objects.get(catedra=self.cat, periodo="2027")
        self.assertRedirects(
            r, reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#cursada-{nueva.pk}",
            fetch_redirect_response=False,
        )
        # Aunque se intente forzar otra materia, el campo se ignora.
        self.client.post(
            reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "cursadas"]),
            {"periodo": "2028", "catedra": self.cat_ajena.pk},
        )
        self.assertTrue(Cursada.objects.filter(catedra=self.cat, periodo="2028").exists())
        self.assertFalse(Cursada.objects.filter(catedra=self.cat_ajena, periodo="2028").exists())

    def test_volver_conserva_la_posicion_con_ancla(self):
        from SCT.models import Actividad
        actividad = Actividad.objects.create(unidad=self.unidad, tipo=self.tipo, nombre="TP ancla")
        detalle = reverse("SCT:materia_detalle", args=[self.cat.pk])
        self.client.force_login(self.doc)
        self.assertContains(self.client.get(detalle), f'id="actividad-{actividad.pk}"')
        self.assertContains(self.client.get(detalle), f'id="unidad-{self.unidad.pk}"')

        url_editar = reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "actividades", actividad.pk])
        self.assertContains(self.client.get(url_editar), f'href="{detalle}#actividad-{actividad.pk}"')
        r = self.client.post(url_editar, {"unidad": self.unidad.pk, "tipo": self.tipo.pk, "nombre": "TP ancla 2"})
        self.assertRedirects(r, f"{detalle}#actividad-{actividad.pk}", fetch_redirect_response=False)

        url_nueva = reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "actividades"]) + f"?unidad={self.unidad.pk}"
        self.assertContains(self.client.get(url_nueva), f'href="{detalle}#unidad-{self.unidad.pk}"')
