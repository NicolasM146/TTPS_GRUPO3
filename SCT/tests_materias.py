from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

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
        self.assertEqual(self.client.get(url).status_code, 403)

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
        self.assertEqual(self.client.get(reverse("SCT:crear_materia")).status_code, 403)

        self.client.force_login(self.admin)
        r = self.client.post(reverse("SCT:crear_materia"), {
            "nombre": "Biofísica",
            "codigo": "BIO-01",
            "anticipacion_minutos": 90,
            "dias_apertura": 5,
            "limite_sct_por_defecto": 4,
        })
        self.assertRedirects(r, reverse("SCT:materias"))
        creada = Catedra.objects.get(codigo="BIO-01")
        self.assertTrue(
            EventoAuditoria.objects.filter(operacion="crear_catedra", entidad_id=creada.pk).exists()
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
            self.client.post(reverse("SCT:eliminar_materia", args=[self.catedra1.pk])).status_code, 403,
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
