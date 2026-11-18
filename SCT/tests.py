from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from .models import (
    Actividad, CambioTransitorio, Catedra, Comision, Cursada, Inscripcion,
    PerfilUsuario, TipoActividad, Turno, Unidad,
)


class RestriccionesSCTTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        catedra = Catedra.objects.create(nombre="Fisiología", codigo="FFB")
        cls.cursada = Cursada.objects.create(catedra=catedra, periodo="2026")
        cls.otra_cursada = Cursada.objects.create(catedra=catedra, periodo="2027")
        cls.comision = Comision.objects.create(cursada=cls.cursada, numero=2)
        cls.alumno = PerfilUsuario.objects.create(
            usuario=get_user_model().objects.create_user("10001/1", is_active=False),
            rol=PerfilUsuario.Rol.ALUMNO, legajo="10001/1", correo="ana@example.com",
        )
        cls.inscripcion = Inscripcion.objects.create(
            alumno=cls.alumno, cursada=cls.cursada, comision=cls.comision,
        )
        unidad = Unidad.objects.create(
            cursada=cls.cursada, numero=1, fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 9, 15),
        )
        cls.actividad = Actividad.objects.create(
            unidad=unidad, tipo=TipoActividad.objects.create(nombre="TP"), nombre="TP 1",
        )
        inicio = timezone.now()
        cls.turnos = [
            Turno.objects.create(actividad=cls.actividad, inicio=inicio + timedelta(days=i),
                                 fin=inicio + timedelta(days=i, hours=2), aula="Aula 1", capacidad=10)
            for i in range(2)
        ]

    def test_una_inscripcion_activa_por_cursada(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Inscripcion.objects.create(
                alumno=self.alumno, cursada=self.cursada, comision=self.comision,
            )
        comision = Comision.objects.create(cursada=self.otra_cursada, numero=2)
        Inscripcion.objects.create(alumno=self.alumno, cursada=self.otra_cursada, comision=comision)

    def test_comision_de_otra_cursada_no_es_valida(self):
        inscripcion = Inscripcion(
            alumno=self.alumno, cursada=self.otra_cursada, comision=self.comision,
        )
        with self.assertRaisesMessage(ValidationError, "La comisión debe pertenecer a la cursada."):
            inscripcion.full_clean()

    def test_cambio_exige_turnos_distintos_y_permite_historial(self):
        origen, destino = self.turnos
        datos = dict(inscripcion=self.inscripcion, actividad=self.actividad, turno_origen=origen)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CambioTransitorio.objects.create(**datos, turno_destino=origen)
        cambio = CambioTransitorio.objects.create(**datos, turno_destino=destino)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CambioTransitorio.objects.create(**datos, turno_destino=destino)
        cambio.estado = CambioTransitorio.Estado.CANCELADO_ALUMNO
        cambio.fecha_cancelacion = timezone.now()
        cambio.save(update_fields=["estado", "fecha_cancelacion"])
        CambioTransitorio.objects.create(**datos, turno_destino=destino)
