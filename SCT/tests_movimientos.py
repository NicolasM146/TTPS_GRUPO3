"""Pruebas de movimientos de cambios transitorios por alumno (RF18)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Actividad, CambioTransitorio, Catedra, Comision, Cursada, Inscripcion,
    PerfilUsuario, TipoActividad, Turno, TurnoComision, Unidad,
)


def crear_perfil(username, rol, nombre="Nombre", apellido="Apellido", legajo=None):
    usuario = get_user_model().objects.create_user(
        username=username, password="Clave-de-prueba-1", first_name=nombre,
        last_name=apellido, email=f"{username}@example.com",
    )
    return PerfilUsuario.objects.create(
        usuario=usuario, rol=rol, legajo=legajo, correo=f"{username}@example.com",
        email_confirmado_en=timezone.now(),
    )


def crear_turno(actividad, inicio, aula, comisiones):
    turno = Turno.objects.create(
        actividad=actividad, inicio=inicio, fin=inicio + timedelta(hours=2),
        aula=aula, capacidad=30,
    )
    for comision in comisiones:
        TurnoComision.objects.create(turno=turno, comision=comision, tipo_vinculo="habitual")
    return turno


class MovimientosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = crear_perfil("admin_mov", "administrador", "Ada", "Admin")
        cls.docente = crear_perfil("doc_mov", "docente", "Dora", "Docente")
        cls.alumno = crear_perfil("alumno_mov", "alumno", "Ana", "Alfa", "91001/1")
        cls.otro = crear_perfil("otro_mov", "alumno", "Beto", "Beta", "91002/1")

        cls.catedra = Catedra.objects.create(nombre="Fisiología", codigo="T-MOV")
        cls.cursada = Cursada.objects.create(catedra=cls.catedra, periodo="2026")
        cls.com1 = Comision.objects.create(cursada=cls.cursada, numero=1)
        cls.com2 = Comision.objects.create(cursada=cls.cursada, numero=2)
        hoy = timezone.localdate()
        cls.unidad = Unidad.objects.create(
            cursada=cls.cursada, numero=1, fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=30),
        )
        tipo = TipoActividad.objects.create(nombre="TP-MOV")
        cls.actividad = Actividad.objects.create(unidad=cls.unidad, tipo=tipo, nombre="TP de movimientos")
        inicio = (timezone.now() + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
        cls.turno_a = crear_turno(cls.actividad, inicio, "Aula A", [cls.com1])
        cls.turno_b = crear_turno(cls.actividad, inicio, "Aula B", [cls.com2])

        cls.insc_alumno = Inscripcion.objects.create(alumno=cls.alumno, cursada=cls.cursada, comision=cls.com1)
        cls.insc_otro = Inscripcion.objects.create(alumno=cls.otro, cursada=cls.cursada, comision=cls.com1)

        cls.sct_activo = CambioTransitorio.objects.create(
            inscripcion=cls.insc_alumno, actividad=cls.actividad,
            turno_origen=cls.turno_a, turno_destino=cls.turno_b,
            creado_por=cls.alumno.usuario,
        )
        cls.sct_cancelado = CambioTransitorio.objects.create(
            inscripcion=cls.insc_alumno, actividad=cls.actividad,
            turno_origen=cls.turno_a, turno_destino=cls.turno_b,
            estado=CambioTransitorio.Estado.CANCELADO_ADMIN,
            fecha_cancelacion=timezone.now(),
            cancelado_por=cls.admin.usuario,
            motivo_cancelacion="Regularización",
        )
        cls.sct_ajeno = CambioTransitorio.objects.create(
            inscripcion=cls.insc_otro, actividad=cls.actividad,
            turno_origen=cls.turno_a, turno_destino=cls.turno_b,
        )

    def url(self, alumno=None):
        return reverse("SCT:movimientos_alumno", args=[(alumno or self.alumno).pk])

    def test_solo_administrador_accede(self):
        self.assertEqual(self.client.get(self.url()).status_code, 302)
        for usuario in (self.docente, self.alumno):
            self.client.force_login(usuario.usuario)
            self.assertEqual(self.client.get(self.url()).status_code, 302)
        self.client.force_login(self.admin.usuario)
        self.assertEqual(self.client.get(self.url()).status_code, 200)

    def test_muestra_solo_movimientos_del_alumno(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(self.url())
        pagina = respuesta.context["pagina"]
        self.assertEqual(pagina.paginator.count, 2)
        self.assertNotIn(self.sct_ajeno, pagina.object_list)
        self.assertContains(respuesta, "TP de movimientos")
        self.assertContains(respuesta, "Comisión 2")
        self.assertContains(respuesta, "tabla-movimientos")
        self.assertNotContains(respuesta, "Beta")

    def test_orden_mas_reciente_primero(self):
        self.client.force_login(self.admin.usuario)
        pagina = self.client.get(self.url()).context["pagina"]
        self.assertEqual(pagina.object_list[0], self.sct_cancelado)
        self.assertEqual(pagina.object_list[1], self.sct_activo)

    def test_muestra_estado_y_cancelacion(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(self.url())
        self.assertContains(respuesta, "Cancelado administrativamente")
        self.assertContains(respuesta, "Regularización")
        self.assertContains(respuesta, "Activo")

    def test_activo_con_turno_pasado_se_muestra_efectivo(self):
        """RF18 usa el mismo estado derivado que el estudiante (D23)."""
        actividad_pasada = Actividad.objects.create(
            unidad=self.unidad, tipo=self.actividad.tipo, nombre="TP anterior",
        )
        origen = crear_turno(
            actividad_pasada, timezone.now() - timedelta(days=2), "Aula P1", [self.com1],
        )
        destino = crear_turno(
            actividad_pasada, timezone.now() - timedelta(days=1), "Aula P2", [self.com2],
        )
        pasado = CambioTransitorio.objects.create(
            inscripcion=self.insc_alumno, actividad=actividad_pasada,
            turno_origen=origen, turno_destino=destino,
        )
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(self.url())
        etiquetas = {
            cambio.pk: cambio.estado_derivado_etiqueta
            for cambio in respuesta.context["pagina"]
        }
        self.assertEqual(etiquetas[self.sct_activo.pk], "Activo")
        self.assertEqual(etiquetas[pasado.pk], "Efectivo")
        self.assertContains(respuesta, "Efectivo")

    def test_filtro_por_fecha(self):
        self.client.force_login(self.admin.usuario)
        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        respuesta = self.client.get(self.url(), {"desde": manana})
        self.assertEqual(respuesta.context["pagina"].paginator.count, 0)
        hoy = timezone.localdate().isoformat()
        respuesta = self.client.get(self.url(), {"desde": hoy, "hasta": hoy})
        self.assertEqual(respuesta.context["pagina"].paginator.count, 2)

    def test_rango_de_fechas_invalido(self):
        self.client.force_login(self.admin.usuario)
        hoy = timezone.localdate()
        respuesta = self.client.get(self.url(), {
            "desde": (hoy + timedelta(days=1)).isoformat(),
            "hasta": hoy.isoformat(),
        })
        self.assertTrue(respuesta.context["formulario"].errors)
        self.assertEqual(respuesta.context["pagina"].paginator.count, 0)

    def test_alumno_inexistente_o_de_otro_rol(self):
        self.client.force_login(self.admin.usuario)
        self.assertEqual(self.client.get(self.url(self.docente)).status_code, 404)
        self.assertEqual(self.client.get(reverse("SCT:movimientos_alumno", args=[99999])).status_code, 404)

    def test_padron_ofrece_el_enlace_al_administrador(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse("SCT:padron"))
        filas = {fila["id"]: fila for fila in respuesta.context["tabla_react"]["filas"]}
        self.assertEqual(
            filas[self.alumno.pk]["movimientos"],
            reverse("SCT:movimientos_alumno", args=[self.alumno.pk]),
        )
