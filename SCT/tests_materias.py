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
        self.assertContains(r, "Nueva cursada")
        self.assertContains(r, "Editar cursada")
        self.assertContains(r, "Nueva comisión")
        self.assertContains(r, "Desactivar cursada")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Nueva cursada")

    def test_cursadas_desactivadas_aparecen_al_final(self):
        cursada_desactivada = Cursada.objects.create(
            catedra=self.cat, periodo="2027", desactivada_en=timezone.now(),
        )
        self.client.force_login(self.doc)

        respuesta = self.client.get(reverse("SCT:materia_detalle", args=[self.cat.pk]))

        html = respuesta.content.decode()
        activa_pos = html.index(f'id="cursada-{self.cursada.pk}"')
        desactivada_pos = html.index(f'id="cursada-{cursada_desactivada.pk}"')
        self.assertLess(activa_pos, desactivada_pos)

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

    def test_creacion_de_recursos_academicos_usa_ancho_completo(self):
        self.client.force_login(self.doc)
        casos = {
            "unidades": "campos-creacion",
            "actividades": "campos-creacion",
            "turnos": "campos-creacion",
        }
        for recurso, marcador in casos.items():
            with self.subTest(recurso=recurso):
                respuesta = self.client.get(
                    reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, recurso]),
                )
                self.assertContains(respuesta, "formulario-gestion--ancho")
                self.assertContains(respuesta, marcador)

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

    def test_docente_gestiona_cursadas_y_comisiones_de_su_catedra(self):
        self.client.force_login(self.doc)
        nueva_cursada_url = reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "cursadas"])
        self.assertEqual(self.client.get(nueva_cursada_url).status_code, 200)
        r_cursada = self.client.post(nueva_cursada_url, {"periodo": "2027"})
        nueva = Cursada.objects.get(catedra=self.cat, periodo="2027")
        self.assertRedirects(
            r_cursada,
            reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#cursada-{nueva.pk}",
            fetch_redirect_response=False,
        )
        editar_cursada_url = reverse(
            "SCT:materia_recurso_editar", args=[self.cat.pk, "cursadas", nueva.pk],
        )
        self.assertEqual(self.client.get(editar_cursada_url).status_code, 200)
        r_editar_cursada = self.client.post(
            editar_cursada_url, {"periodo": "2027-2", "fecha_cierre": ""},
        )
        self.assertRedirects(
            r_editar_cursada,
            reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#cursada-{nueva.pk}",
            fetch_redirect_response=False,
        )
        nueva.refresh_from_db()
        self.assertEqual(nueva.periodo, "2027-2")

        comisiones_url = reverse("SCT:materia_recurso_nuevo", args=[self.cat.pk, "comisiones"])
        r_comision = self.client.post(comisiones_url + f"?cursada={nueva.pk}", {
            "cursada": nueva.pk, "numero": 2,
        })
        self.assertRedirects(
            r_comision,
            reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#cursada-{nueva.pk}",
            fetch_redirect_response=False,
        )
        creada = Comision.objects.get(cursada=nueva, numero=2)

        url_editar = reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "comisiones", creada.pk])
        r_editar = self.client.post(url_editar, {"cursada": nueva.pk, "numero": 3})
        self.assertRedirects(
            r_editar,
            reverse("SCT:materia_detalle", args=[self.cat.pk]) + f"#cursada-{nueva.pk}",
            fetch_redirect_response=False,
        )
        creada.refresh_from_db()
        self.assertEqual(creada.numero, 3)

        otro_docente_url = reverse("SCT:materia_recurso_nuevo", args=[self.cat_ajena.pk, "cursadas"])
        self.client.force_login(self.otro_doc)
        self.assertEqual(self.client.get(otro_docente_url).status_code, 200)
        self.assertEqual(self.client.get(nueva_cursada_url).status_code, 404)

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


class DesactivarCursadaTests(TestCase):
    def setUp(self):
        from datetime import timedelta
        from SCT.models import Actividad, TipoActividad, Turno, TurnoComision, Unidad

        User = get_user_model()
        self.admin = User.objects.create_user("adm_cur", "adm_cur@example.com", "Clave123!")
        PerfilUsuario.objects.create(
            usuario=self.admin, rol=PerfilUsuario.Rol.ADMIN, correo="adm_cur@example.com",
        )
        self.doc = User.objects.create_user("doc_cur", "doc_cur@example.com", "Clave123!")
        self.p_doc = PerfilUsuario.objects.create(
            usuario=self.doc, rol=PerfilUsuario.Rol.DOCENTE, correo="doc_cur@example.com",
        )
        self.alu = User.objects.create_user("alu_cur", "alu_cur@example.com", "Clave123!")
        self.p_alu = PerfilUsuario.objects.create(
            usuario=self.alu, rol=PerfilUsuario.Rol.ALUMNO, correo="alu_cur@example.com", legajo="88001/1",
        )

        self.cat = Catedra.objects.create(
            nombre="Anatomía", codigo="ANA-01",
            anticipacion_minutos=60, dias_apertura=7, limite_sct_por_defecto=5,
        )
        self.cat_otra = Catedra.objects.create(
            nombre="Biología", codigo="BIO-02",
            anticipacion_minutos=60, dias_apertura=7, limite_sct_por_defecto=5,
        )
        MembresiaDocente.objects.create(docente=self.p_doc, catedra=self.cat)
        MembresiaDocente.objects.create(docente=self.p_doc, catedra=self.cat_otra)

        self.hoy = timezone.localdate()
        self.cursada_vigente = Cursada.objects.create(
            catedra=self.cat, periodo="2026-2C", fecha_cierre=self.hoy + timedelta(days=15),
        )
        self.cursada_terminada = Cursada.objects.create(
            catedra=self.cat_otra, periodo="2026-1C", fecha_cierre=self.hoy - timedelta(days=2),
        )
        self.com_vigente = Comision.objects.create(cursada=self.cursada_vigente, numero=1)
        self.com_terminada = Comision.objects.create(cursada=self.cursada_terminada, numero=1)
        self.uni_vigente = Unidad.objects.create(
            cursada=self.cursada_vigente, numero=1,
            fecha_inicio=self.hoy, fecha_fin=self.hoy + timedelta(days=20),
        )
        self.uni_terminada = Unidad.objects.create(
            cursada=self.cursada_terminada, numero=1,
            fecha_inicio=self.hoy - timedelta(days=30), fecha_fin=self.hoy - timedelta(days=2),
        )
        tipo = TipoActividad.objects.create(nombre="Teórico")
        self.act_vigente = Actividad.objects.create(unidad=self.uni_vigente, tipo=tipo, nombre="Act Vigente")
        self.act_terminada = Actividad.objects.create(unidad=self.uni_terminada, tipo=tipo, nombre="Act Terminada")
        inicio_futuro = timezone.now() + timedelta(days=5)
        self.turno_vigente = Turno.objects.create(
            actividad=self.act_vigente, inicio=inicio_futuro, fin=inicio_futuro + timedelta(hours=2),
            aula="A1", capacidad=30,
        )
        TurnoComision.objects.create(turno=self.turno_vigente, comision=self.com_vigente, tipo_vinculo="habitual")
        self.turno_terminada = Turno.objects.create(
            actividad=self.act_terminada, inicio=inicio_futuro, fin=inicio_futuro + timedelta(hours=2),
            aula="A2", capacidad=30,
        )
        TurnoComision.objects.create(turno=self.turno_terminada, comision=self.com_terminada, tipo_vinculo="habitual")

    def test_permisos_y_ubicacion_del_boton_desactivar_cursada(self):
        detalle = reverse("SCT:materia_detalle", args=[self.cat.pk])
        desactivar = reverse("SCT:materia_cursada_desactivar", args=[self.cat.pk, self.cursada_vigente.pk])

        self.client.force_login(self.doc)
        r_doc = self.client.get(detalle)
        self.assertContains(r_doc, "Nueva unidad")
        self.assertContains(r_doc, "Desactivar cursada")
        r_confirmacion = self.client.post(desactivar)
        self.assertEqual(r_confirmacion.status_code, 200)
        self.assertContains(r_confirmacion, "Segunda confirmación")
        self.cursada_vigente.refresh_from_db()
        self.assertIsNone(self.cursada_vigente.desactivada_en)

        self.client.force_login(self.admin)
        r_adm = self.client.get(detalle)
        html = r_adm.content.decode()
        self.assertIn("Nueva unidad", html)
        self.assertIn("Desactivar cursada", html)
        self.assertLess(html.index("Nueva unidad"), html.index("Desactivar cursada"))

    def test_docente_puede_desactivar_cursada_de_su_catedra(self):
        detalle = reverse("SCT:materia_detalle", args=[self.cat.pk])
        desactivar = reverse("SCT:materia_cursada_desactivar", args=[self.cat.pk, self.cursada_vigente.pk])
        self.client.force_login(self.doc)

        respuesta = self.client.post(desactivar, {"confirmacion_anticipada": "1"})

        self.assertRedirects(
            respuesta, f"{detalle}#cursada-{self.cursada_vigente.pk}", fetch_redirect_response=False,
        )
        self.cursada_vigente.refresh_from_db()
        self.assertIsNotNone(self.cursada_vigente.desactivada_en)
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="desactivar_cursada", actor=self.doc,
            entidad="cursada", entidad_id=self.cursada_vigente.pk,
        ).exists())

    def test_desactivar_antes_de_fecha_cierre_requiere_doble_confirmacion(self):
        self.client.force_login(self.admin)
        detalle = reverse("SCT:materia_detalle", args=[self.cat.pk])
        r = self.client.get(detalle)
        self.assertContains(r, "Desactivar cursada")
        self.assertNotContains(r, "La cursada ya terminó")
        self.assertContains(r, "data-confirmacion-doble-mensaje=")
        self.assertContains(r, "aún no termina")

        url = reverse("SCT:materia_cursada_desactivar", args=[self.cat.pk, self.cursada_vigente.pk])
        # Primer POST sin segunda confirmación no desactiva y muestra la segunda confirmación.
        r1 = self.client.post(url, {"confirmacion_anticipada": "0"})
        self.assertEqual(r1.status_code, 200)
        self.assertContains(r1, "Segunda confirmación")
        self.cursada_vigente.refresh_from_db()
        self.assertIsNone(self.cursada_vigente.desactivada_en)

        # Segundo POST con confirmación anticipada desactiva y audita.
        r2 = self.client.post(url, {"confirmacion_anticipada": "1"})
        self.assertRedirects(
            r2, f"{detalle}#cursada-{self.cursada_vigente.pk}", fetch_redirect_response=False,
        )
        self.cursada_vigente.refresh_from_db()
        self.assertIsNotNone(self.cursada_vigente.desactivada_en)
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="desactivar_cursada", entidad="cursada", entidad_id=self.cursada_vigente.pk,
        ).exists())

        r_post = self.client.get(detalle)
        self.assertContains(r_post, "Desactivada")
        self.assertNotContains(r_post, "Desactivar cursada")
        self.assertNotContains(r_post, "Nueva unidad")

    def test_cursada_con_cierre_pasado_incita_en_boton_y_desactiva_directo(self):
        self.client.force_login(self.admin)
        detalle = reverse("SCT:materia_detalle", args=[self.cat_otra.pk])
        r = self.client.get(detalle)
        self.assertContains(r, 'data-confirmacion-tono="peligro"')
        self.assertContains(r, "La cursada ya terminó · Desactivar cursada")
        self.assertContains(r, "boton--advertencia")
        self.assertNotContains(r, "data-confirmacion-doble-mensaje=")

        url = reverse("SCT:materia_cursada_desactivar", args=[self.cat_otra.pk, self.cursada_terminada.pk])
        r_post = self.client.post(url)
        self.assertRedirects(
            r_post, f"{detalle}#cursada-{self.cursada_terminada.pk}", fetch_redirect_response=False,
        )
        self.cursada_terminada.refresh_from_db()
        self.assertIsNotNone(self.cursada_terminada.desactivada_en)

    def test_cursada_desactivada_desaparece_de_listados_operativos(self):
        from datetime import timedelta
        from django.core.files.uploadedfile import SimpleUploadedFile
        from SCT.forms.academico import formulario
        from SCT.forms.docentes import ExcepcionalForm, FilaAsignacionForm, SelectorCatedraForm
        from SCT.forms.usuarios import CuentaForm, ImportacionForm
        from SCT.services.academico import desactivar_cursada, guardar
        from SCT.services.docentes import asignar_docentes
        from SCT.services.estadisticas import cursadas as cursadas_estadisticas
        from SCT.services.padron import importar_padron

        Inscripcion.objects.create(alumno=self.p_alu, cursada=self.cursada_terminada, comision=self.com_terminada)
        desactivar_cursada(self.admin, self.cursada_terminada.pk)

        form_imp = ImportacionForm(actor=self.admin)
        self.assertNotIn(self.cursada_terminada, form_imp.fields["cursada"].queryset)
        self.assertIn(self.cursada_vigente, form_imp.fields["cursada"].queryset)

        archivo = SimpleUploadedFile(
            "padron.csv",
            b"legajo,apellido,nombre,correo,comision\n88002/1,Perez,Juan,juan@example.com,1\n",
            content_type="text/csv",
        )
        with self.assertRaisesMessage(ValidationError, "desactivada"):
            importar_padron(self.admin, self.cursada_terminada.pk, archivo)

        form_selector = SelectorCatedraForm(user=self.admin)
        self.assertNotIn(self.cat_otra, form_selector.fields["catedra"].queryset)
        self.assertIn(self.cat, form_selector.fields["catedra"].queryset)

        form_unidad = formulario("unidades")(user=self.admin)
        self.assertNotIn(self.cursada_terminada, form_unidad.fields["cursada"].queryset)
        self.assertIn(self.cursada_vigente, form_unidad.fields["cursada"].queryset)

        form_act = formulario("actividades")(user=self.admin)
        self.assertNotIn(self.uni_terminada, form_act.fields["unidad"].queryset)
        self.assertIn(self.uni_vigente, form_act.fields["unidad"].queryset)

        form_turno = formulario("turnos")(user=self.admin)
        self.assertNotIn(self.act_terminada, form_turno.fields["actividad"].queryset)
        self.assertIn(self.act_vigente, form_turno.fields["actividad"].queryset)
        self.assertNotIn(self.com_terminada, form_turno.fields["comisiones"].queryset)
        self.assertIn(self.com_vigente, form_turno.fields["comisiones"].queryset)

        form_asig = FilaAsignacionForm()
        self.assertNotIn(self.cat_otra, form_asig.fields["catedra"].queryset)
        self.assertNotIn(self.com_terminada, form_asig.fields["comision"].queryset)
        self.assertNotIn(self.uni_terminada, form_asig.fields["unidad"].queryset)
        self.assertNotIn(self.turno_terminada, form_asig.fields["turno"].queryset)
        with self.assertRaisesMessage(ValidationError, "desactivada"):
            asignar_docentes(
                self.admin, self.p_doc.pk, [self.com_terminada.pk], [self.uni_terminada.pk], "fija",
            )

        form_exc = ExcepcionalForm(actor=self.admin)
        self.assertNotIn(self.turno_terminada, form_exc.fields["turno"].queryset)
        self.assertIn(self.turno_vigente, form_exc.fields["turno"].queryset)

        form_cuenta = CuentaForm()
        self.assertNotIn(self.com_terminada, form_cuenta.fields["comisiones"].queryset)
        self.assertIn(self.com_vigente, form_cuenta.fields["comisiones"].queryset)

        # Editar un alumno ya inscripto en cursada desactivada conserva su comisión sin exigir baja.
        self.client.force_login(self.admin)
        r_edit_alu = self.client.get(reverse("SCT:editar_usuario", args=[self.p_alu.pk]))
        self.assertIn(self.com_terminada, r_edit_alu.context["formulario"].fields["comisiones"].queryset)

        # Crear unidad directamente por servicio en cursada desactivada falla.
        form_unidad_invalida = formulario("unidades")(
            {
                "cursada": self.cursada_terminada.pk, "numero": 2,
                "fecha_inicio": self.hoy, "fecha_fin": self.hoy + timedelta(days=5),
            },
            user=self.admin,
        )
        self.assertFalse(form_unidad_invalida.is_valid())
        with self.assertRaises(ValidationError):
            guardar(self.admin, "unidades", form_unidad_invalida)

        # Estadísticas históricas conservan la cursada desactivada.
        self.assertIn(self.cursada_terminada, cursadas_estadisticas())

        # Editar cursada permite fijar fecha_cierre opcional.
        self.client.post(
            reverse("SCT:materia_recurso_editar", args=[self.cat.pk, "cursadas", self.cursada_vigente.pk]),
            {"periodo": "2026-2C", "fecha_cierre": (self.hoy - timedelta(days=1)).strftime("%Y-%m-%d")},
        )
        self.cursada_vigente.refresh_from_db()
        self.assertTrue(self.cursada_vigente.cierre_pasado(self.hoy))

    def test_desactivar_cursada_libera_asignaciones_docentes(self):
        from SCT.models import AsignacionDocente

        asignacion = AsignacionDocente.objects.create(
            docente=self.p_doc,
            comision=self.com_vigente,
            unidad=self.uni_vigente,
            turno=self.turno_vigente,
            modalidad=AsignacionDocente.Modalidad.ROTATIVA,
        )
        asignacion_id = asignacion.pk
        self.client.force_login(self.admin)

        r = self.client.post(
            reverse("SCT:materia_cursada_desactivar", args=[self.cat.pk, self.cursada_vigente.pk]),
            {"confirmacion_anticipada": "1"},
        )

        self.assertEqual(r.status_code, 302)
        self.assertFalse(AsignacionDocente.objects.filter(pk=asignacion_id).exists())
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="RF22_baja", entidad="asignaciondocente", entidad_id=asignacion_id,
            actor=self.admin, catedra=self.cat,
        ).exists())

    def test_eliminar_catedra_con_cursada_desactivada_sin_docentes_asignados(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("SCT:materia_cursada_desactivar", args=[self.cat_otra.pk, self.cursada_terminada.pk]),
        )
        self.cursada_terminada.refresh_from_db()
        self.assertIsNotNone(self.cursada_terminada.desactivada_en)

        r = self.client.post(reverse("SCT:eliminar_materia", args=[self.cat_otra.pk]))

        self.assertRedirects(r, reverse("SCT:materias"))
        self.assertFalse(Catedra.objects.filter(pk=self.cat_otra.pk).exists())
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="eliminar_catedra", entidad="catedra", entidad_id=self.cat_otra.pk,
        ).exists())

    def test_eliminar_catedra_bloquea_si_cursada_desactivada_conserva_asignacion(self):
        from SCT.models import AsignacionDocente

        AsignacionDocente.objects.create(
            docente=self.p_doc,
            comision=self.com_vigente,
            unidad=self.uni_vigente,
            turno=self.turno_vigente,
            modalidad=AsignacionDocente.Modalidad.ROTATIVA,
        )
        self.cursada_vigente.desactivada_en = timezone.now()
        self.cursada_vigente.save(update_fields=["desactivada_en"])
        self.client.force_login(self.admin)

        r = self.client.post(reverse("SCT:eliminar_materia", args=[self.cat.pk]))

        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "tiene docentes asignados")
        self.assertTrue(Catedra.objects.filter(pk=self.cat.pk).exists())

    def test_cursada_sin_fecha_cierre_requiere_doble_confirmacion_y_flujo_get_post(self):
        cursada_sin_fecha = Cursada.objects.create(catedra=self.cat, periodo="2027-Anual")
        self.client.force_login(self.admin)
        detalle = reverse("SCT:materia_detalle", args=[self.cat.pk])
        r_det = self.client.get(detalle)
        self.assertContains(r_det, "Cursada 2027-Anual")
        url = reverse("SCT:materia_cursada_desactivar", args=[self.cat.pk, cursada_sin_fecha.pk])

        r_get = self.client.get(url)
        self.assertEqual(r_get.status_code, 200)
        self.assertContains(r_get, "aún no termina")
        self.assertContains(r_get, "Continuar con la desactivación")

        r_paso1 = self.client.post(url, {"confirmacion_anticipada": "0"})
        self.assertEqual(r_paso1.status_code, 200)
        self.assertContains(r_paso1, "Segunda confirmación")
        cursada_sin_fecha.refresh_from_db()
        self.assertIsNone(cursada_sin_fecha.desactivada_en)

        r_paso2 = self.client.post(url, {"confirmacion_anticipada": "1"})
        self.assertRedirects(r_paso2, f"{detalle}#cursada-{cursada_sin_fecha.pk}", fetch_redirect_response=False)
        cursada_sin_fecha.refresh_from_db()
        self.assertIsNotNone(cursada_sin_fecha.desactivada_en)

