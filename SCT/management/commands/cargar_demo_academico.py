"""Datos ficticios e idempotentes para recorrer el módulo académico."""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from SCT.acceso_demo import DNI_DEMO, habilitado, perfil_demo
from SCT.models import (
    Actividad, Catedra, Comision, Cursada, EventoAuditoria,
    Inscripcion, PerfilUsuario, TipoActividad, Turno, TurnoComision, Unidad,
)
from SCT.services.academico import CODIGO_CATEDRA_DEMO, CODIGO_HISTOLOGIA_DEMO, COMISIONES_DEMO

NOMBRE_PRACTICO = "Trabajo práctico de fisiología"
NOMBRE_TALLER = "Taller de discusión"


class Command(BaseCommand):
    help = "Carga datos ficticios DEMO sin reemplazar usuarios ni registros existentes."

    def add_arguments(self, parser):
        parser.add_argument("--con-acceso", action="store_true", help="Prepara los dos DNI de prueba.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Los datos de ejemplo solo se cargan con DEBUG=True.")
        if options["con_acceso"] and not habilitado():
            raise CommandError("Para preparar los DNI definí SCT_ACCESO_DEMO=1.")
        catedra, nueva = Catedra.objects.get_or_create(
            codigo=CODIGO_CATEDRA_DEMO,
            defaults={
                "nombre": "Fisiología y Física Biológica · Demo",
                "anticipacion_minutos": 60,
                "dias_apertura": 7,
                "limite_sct_por_defecto": 3,
            },
        )
        if nueva:
            self.cargar_base(catedra)

        nuevos_turnos = self.agregar_alternativas(catedra)
        if nueva or nuevos_turnos:
            EventoAuditoria.objects.create(
                catedra=catedra, operacion="carga_demo", entidad="catedra",
                entidad_id=catedra.pk,
                despues={"codigo": catedra.codigo, "alternativas_agregadas": nuevos_turnos},
            )
        self.stdout.write(self.style.SUCCESS(
            f"Cronograma de ejemplo listo. Se agregaron {nuevos_turnos} turnos alternativos.",
        ))
        self.agregar_histologia()
        if options["con_acceso"]:
            self.preparar_acceso()

    def agregar_histologia(self):
        catedra, nueva = Catedra.objects.get_or_create(
            codigo=CODIGO_HISTOLOGIA_DEMO,
            defaults={
                "nombre": "Histología y Embriología · Demo",
                "anticipacion_minutos": 60,
                "dias_apertura": 7,
                "limite_sct_por_defecto": 3,
            },
        )
        if not nueva:
            return

        alumno = perfil_demo("1")
        if not alumno:
            raise CommandError("No se encontró el primer alumno ficticio para inscribirlo en Histología.")
        fecha = timezone.localdate() + timedelta(days=4)
        cursada = Cursada.objects.create(catedra=catedra, periodo=str(fecha.year))
        unidad = Unidad.objects.create(
            cursada=cursada, numero=1, fecha_inicio=fecha, fecha_fin=fecha + timedelta(days=13),
        )
        tipo, _ = TipoActividad.objects.get_or_create(nombre="TP")
        actividad = Actividad.objects.create(
            unidad=unidad, tipo=tipo, nombre="Trabajo práctico de tejidos",
        )
        for numero, hora in ((3, 10), (4, 15)):
            comision = Comision.objects.create(cursada=cursada, numero=numero)
            if numero == 3:
                Inscripcion.objects.create(alumno=alumno, cursada=cursada, comision=comision)
            desde = timezone.make_aware(datetime.combine(fecha, time(hora)))
            turno = Turno.objects.create(
                actividad=actividad, inicio=desde, fin=desde + timedelta(hours=2),
                aula="Laboratorio de Histología · Demo", capacidad=6,
            )
            TurnoComision.objects.create(
                turno=turno, comision=comision, tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
            )
        EventoAuditoria.objects.create(
            catedra=catedra, operacion="carga_demo", entidad="catedra",
            entidad_id=catedra.pk, despues={"codigo": catedra.codigo},
        )
        self.stdout.write(self.style.SUCCESS("Histología cargada para el primer alumno ficticio."))

    def preparar_acceso(self):
        for dni, comision in DNI_DEMO.items():
            perfil = perfil_demo(comision)
            if not perfil or perfil.usuario.has_usable_password() or perfil.dni not in ("", dni):
                raise CommandError(f"No se pudo preparar el alumno ficticio de la comisión {comision}.")
            if perfil.dni != dni:
                perfil.dni = dni
                perfil.save(update_fields=["dni"])
            if not perfil.usuario.is_active:
                perfil.usuario.is_active = True
                perfil.usuario.save(update_fields=["is_active"])
        self.stdout.write(self.style.SUCCESS("DNI de prueba preparados para las comisiones 1 y 2."))

    def cargar_base(self, catedra):
        cursada = Cursada.objects.create(catedra=catedra, periodo=str(timezone.localdate().year))
        comisiones = {}
        for numero, (nombre, legajo) in COMISIONES_DEMO.items():
            if get_user_model().objects.filter(username=nombre).exists():
                raise CommandError(f"Ya existe {nombre}. Se canceló la carga para no sobrescribirlo.")
            user = get_user_model().objects.create_user(
                username=nombre, email=f"{nombre}@example.com", is_active=False,
            )
            alumno = PerfilUsuario.objects.create(
                usuario=user, rol=PerfilUsuario.Rol.ALUMNO, legajo=legajo, correo=user.email,
            )
            comision = Comision.objects.create(cursada=cursada, numero=int(numero))
            comisiones[numero] = comision
            Inscripcion.objects.create(
                alumno=alumno, cursada=cursada, comision=comision,
            )

        inicio = timezone.localdate() + timedelta(days=4)
        unidad = Unidad.objects.create(
            cursada=cursada, numero=1, fecha_inicio=inicio, fecha_fin=inicio + timedelta(days=13),
        )
        tp, _ = TipoActividad.objects.get_or_create(nombre="TP")
        taller, _ = TipoActividad.objects.get_or_create(nombre="TdD1")
        practico = Actividad.objects.create(
            unidad=unidad, tipo=tp, nombre=NOMBRE_PRACTICO,
        )
        discusion = Actividad.objects.create(
            unidad=unidad, tipo=taller, nombre=NOMBRE_TALLER,
        )
        horarios = [
            (practico, 0, 9, "Aula Demo 1", 5, "1", False),
            (practico, 1, 11, "Aula Demo 2", 5, "2", False),
            (discusion, 2, 10, "Aula Demo 1", 1, "1", False),
            (discusion, 2, 14, "Aula Demo 2", 4, "2", False),
            (practico, 3, 14, "Aula Demo 3", 3, "1", True),
        ]
        for actividad, dias, hora, aula, capacidad, numero, recuperacion in horarios:
            desde = timezone.make_aware(datetime.combine(inicio + timedelta(days=dias), time(hora)))
            turno = Turno.objects.create(
                actividad=actividad, inicio=desde, fin=desde + timedelta(hours=2),
                aula=aula, capacidad=capacidad, es_recuperacion=recuperacion,
            )
            vinculo = (
                TurnoComision.Vinculo.HABILITADA if recuperacion else TurnoComision.Vinculo.HABITUAL
            )
            TurnoComision.objects.create(
                turno=turno, comision=comisiones[numero], tipo_vinculo=vinculo,
            )

    def agregar_alternativas(self, catedra):
        actividades = list(Actividad.objects.filter(
            unidad__cursada__catedra=catedra, unidad__numero=1,
            nombre__in=(NOMBRE_PRACTICO, NOMBRE_TALLER),
        ).select_related("unidad").order_by("pk"))
        if len(actividades) != 2 or actividades[0].unidad_id != actividades[1].unidad_id:
            raise CommandError("No se encontraron las dos actividades de la unidad ficticia original.")

        creados = 0
        for numero in range(3, 9):
            comision, _ = Comision.objects.get_or_create(
                cursada_id=actividades[0].unidad.cursada_id, numero=numero,
            )
            for indice, actividad in enumerate(actividades):
                if TurnoComision.objects.filter(
                    turno__actividad=actividad, comision=comision,
                    tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
                ).exists():
                    continue
                fecha = actividad.unidad.fecha_inicio + timedelta(days=4 + 3 * indice + (numero - 3) // 2)
                if fecha > actividad.unidad.fecha_fin:
                    raise CommandError("La unidad ficticia no tiene fechas suficientes para los ejemplos.")
                hora = time(9 if numero % 2 else 15)
                desde = timezone.make_aware(datetime.combine(fecha, hora))
                turno = Turno.objects.create(
                    actividad=actividad, inicio=desde, fin=desde + timedelta(hours=2),
                    aula=f"Aula Demo {numero}", capacidad=12 + numero,
                    limite_sct=0 if numero == 8 else None,
                )
                TurnoComision.objects.create(
                    turno=turno, comision=comision, tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
                )
                creados += 1
        return creados
