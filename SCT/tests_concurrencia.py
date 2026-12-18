"""Pruebas que requieren locks reales de PostgreSQL (RF12/RF13)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection
from django.test import TransactionTestCase
from django.utils import timezone

from SCT.models import Actividad, Catedra, Comision, Cursada, Inscripcion, PerfilUsuario
from SCT.models import TipoActividad, Turno, TurnoComision, Unidad
from SCT.services.cambios import solicitar_sct


@skipUnless(connection.vendor == "postgresql", "Requiere PostgreSQL para locks reales")
class SolicitudConcurrentePostgreSQLTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.catedra = Catedra.objects.create(
            nombre="Concurrencia", codigo="CONC", dias_apertura=30,
            limite_sct_por_defecto=5,
        )
        cursada = Cursada.objects.create(catedra=self.catedra, periodo="2026")
        comision_origen = Comision.objects.create(cursada=cursada, numero=1)
        comision_destino = Comision.objects.create(cursada=cursada, numero=2)
        unidad = Unidad.objects.create(
            cursada=cursada, numero=1, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=30),
        )
        actividad = Actividad.objects.create(
            unidad=unidad, tipo=TipoActividad.objects.create(nombre="TP concurrencia"),
            nombre="TP concurrencia",
        )
        inicio = timezone.now() + timedelta(days=2)
        origen = Turno.objects.create(
            actividad=actividad, inicio=inicio, fin=inicio + timedelta(hours=2),
            aula="Origen", capacidad=30,
        )
        destino = Turno.objects.create(
            actividad=actividad, inicio=inicio, fin=inicio + timedelta(hours=2),
            aula="Destino", capacidad=2,
        )
        TurnoComision.objects.create(turno=origen, comision=comision_origen, tipo_vinculo="habitual")
        TurnoComision.objects.create(turno=destino, comision=comision_destino, tipo_vinculo="habitual")
        for indice in (1, 2):
            usuario = get_user_model().objects.create_user(f"concurrente{indice}")
            perfil = PerfilUsuario.objects.create(
                usuario=usuario, rol=PerfilUsuario.Rol.ALUMNO,
                legajo=f"9900{indice}/1", correo=f"concurrente{indice}@example.com",
            )
            Inscripcion.objects.create(alumno=perfil, cursada=cursada, comision=comision_origen)
        ocupante = get_user_model().objects.create_user("ocupante")
        perfil_ocupante = PerfilUsuario.objects.create(
            usuario=ocupante, rol=PerfilUsuario.Rol.ALUMNO,
            legajo="99003/1", correo="ocupante@example.com",
        )
        Inscripcion.objects.create(alumno=perfil_ocupante, cursada=cursada, comision=comision_destino)
        self.destino_id = destino.pk
        self.usuarios_ids = list(
            get_user_model().objects.filter(username__startswith="concurrente")
            .values_list("pk", flat=True)
        )

    def test_solo_uno_gana_el_ultimo_cupo(self):
        barrera = Barrier(2)

        def solicitar(usuario_id):
            close_old_connections()
            try:
                usuario = get_user_model().objects.get(pk=usuario_id)
                barrera.wait(timeout=10)
                try:
                    solicitar_sct(usuario, self.destino_id)
                    return "ok"
                except ValidationError:
                    return "rechazado"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as ejecutores:
            resultados = list(ejecutores.map(solicitar, self.usuarios_ids))

        self.assertEqual(sorted(resultados), ["ok", "rechazado"])
