"""Carga un conjunto sintético para probar las pantallas locales del SCT."""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from SCT.models import (
    Actividad, Catedra, Comision, Cursada, EventoAuditoria, Inscripcion,
    MembresiaDocente, PerfilUsuario, TipoActividad, Turno, TurnoComision, Unidad,
)

CLAVE_DEMO = "SCT-Demo-2026!"
CATEDRAS = ("Fisiología", "Histología", "Biofísica")
NOMBRES = ("Ana", "Lucía", "Martín", "Sofía", "Tomás", "Valentina", "Juan", "Camila", "Mateo", "Julia")
APELLIDOS = ("Pérez", "González", "Fernández", "Rodríguez", "López", "García", "Martínez", "Díaz")


class Command(BaseCommand):
    help = "Agrega datos sintéticos para desarrollo sin modificar registros existentes."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("La carga de prueba requiere DEBUG=True.")
        self.clave = make_password(CLAVE_DEMO)
        self.creados = 0
        admin = self.crear_usuario("admin", "administrador", "Administración", "Demo")
        docentes = [
            self.crear_usuario(f"docente{i}", "docente", NOMBRES[i], APELLIDOS[i])
            for i in range(1, 4)
        ]
        alumnos = [
            self.crear_usuario(
                f"alumno{i:03d}", "alumno", NOMBRES[(i - 1) % len(NOMBRES)],
                APELLIDOS[((i - 1) // len(NOMBRES)) % len(APELLIDOS)],
                legajo=f"258{i:02d}/6",
            )
            for i in range(1, 121)
        ]
        for indice, nombre in enumerate(CATEDRAS):
            self.crear_catedra(indice, nombre, docentes[indice], alumnos)
        self.crear_accesos_rapidos()
        self.stdout.write(self.style.SUCCESS(f"Carga de prueba terminada: {self.creados} registros nuevos."))
        self.stdout.write(f"Administrador: {admin.correo} · clave de prueba: {CLAVE_DEMO}")
        self.stdout.write(f"Docente: {docentes[0].correo} · estudiante: {alumnos[0].legajo}")
        self.stdout.write("Todas las cuentas de prueba usan la misma clave indicada arriba.")
        self.stdout.write("Accesos rápidos: admin@example.com, docente@example.com o legajo 1234; contraseña: 1234.")

    def crear_accesos_rapidos(self):
        cuentas = (
            ("sct_rapido_admin", "admin@example.com", "administrador", None),
            ("sct_rapido_docente", "docente@example.com", "docente", None),
            ("sct_rapido_alumno", "alumno-rapido@example.com", "alumno", "1234"),
        )
        perfiles = []
        for username, correo, rol, legajo in cuentas:
            usuario = get_user_model().objects.filter(username=username).first()
            if usuario:
                perfil = PerfilUsuario.objects.filter(usuario=usuario, correo=correo, rol=rol, legajo=legajo).first()
                if not perfil or usuario.is_staff or usuario.is_superuser:
                    raise CommandError(f"El identificador {username} ya pertenece a otra cuenta.")
            else:
                if PerfilUsuario.objects.filter(correo__iexact=correo).exists() or (legajo and PerfilUsuario.objects.filter(legajo=legajo).exists()):
                    raise CommandError(f"El correo o legajo de {username} ya está en uso.")
                usuario = get_user_model().objects.create_user(username, email=correo, password='1234', first_name=rol.title(), last_name='Prueba')
                perfil = PerfilUsuario.objects.create(usuario=usuario, correo=correo, rol=rol, legajo=legajo, email_confirmado_en=timezone.now())
                self.registrar(perfil)
            perfiles.append(perfil)
        for catedra in Catedra.objects.filter(codigo__in=[f'SCT-PRUEBA-{i}' for i in range(1, 4)]):
            MembresiaDocente.objects.get_or_create(docente=perfiles[1], catedra=catedra)
            comision = Comision.objects.get(cursada__catedra=catedra, cursada__periodo='PRUEBA', numero=1)
            inscripcion, creada = Inscripcion.objects.get_or_create(alumno=perfiles[2], cursada=comision.cursada, fecha_baja__isnull=True, defaults={'comision': comision})
            if creada:
                self.registrar(inscripcion)

    def registrar(self, objeto):
        self.creados += 1
        EventoAuditoria.objects.create(
            rol_actor="Sistema", operacion="carga_datos_prueba", entidad=objeto._meta.model_name,
            entidad_id=objeto.pk,
        )

    def crear_usuario(self, sufijo, rol, nombre, apellido, legajo=None):
        username = f"sct_prueba_{sufijo}"
        correo = f"{username}@example.com"
        usuario = get_user_model().objects.filter(username=username).first()
        if usuario:
            perfil = PerfilUsuario.objects.filter(usuario=usuario, correo=correo, rol=rol).first()
            if (perfil is None or usuario.is_staff or usuario.is_superuser
                    or (perfil.rol == "alumno" and not perfil.legajo.startswith(("258", "DEMO-SCT-")))):
                raise CommandError(f"El identificador {username} ya pertenece a otra cuenta.")
            if perfil.legajo != legajo:
                legajo_demo_anterior = perfil.legajo and (
                    (perfil.legajo.startswith("258") and "/" in perfil.legajo)
                    or perfil.legajo.startswith("DEMO-SCT-")
                )
                if rol != "alumno" or not legajo_demo_anterior:
                    raise CommandError(f"El identificador {username} ya pertenece a otra cuenta.")
                perfil.legajo = legajo
                perfil.save(update_fields=["legajo"])
            return perfil
        if PerfilUsuario.objects.filter(correo__iexact=correo).exists() or (
            legajo and PerfilUsuario.objects.filter(legajo=legajo).exists()
        ):
            raise CommandError(f"El correo o legajo de {username} ya está en uso.")
        usuario = get_user_model().objects.create(
            username=username, email=correo, first_name=nombre, last_name=apellido,
            password=self.clave, is_active=True,
        )
        perfil = PerfilUsuario.objects.create(
            usuario=usuario, correo=correo, rol=rol, legajo=legajo,
            email_confirmado_en=timezone.now(),
        )
        self.registrar(perfil)
        return perfil

    def crear_catedra(self, indice, nombre, docente, alumnos):
        codigo = f"SCT-PRUEBA-{indice + 1}"
        nombre_demo = nombre
        catedra, nueva = Catedra.objects.get_or_create(
            codigo=codigo, defaults={"nombre": nombre_demo, "anticipacion_minutos": 60,
                                     "dias_apertura": 30, "limite_sct_por_defecto": 5},
        )
        if not nueva and catedra.nombre not in (nombre_demo, f"{nombre} · Datos de prueba"):
            raise CommandError(f"El código {codigo} pertenece a otra cátedra.")
        if not nueva and catedra.nombre != nombre_demo:
            catedra.nombre = nombre_demo
            catedra.save(update_fields=["nombre"])
        if nueva:
            self.registrar(catedra)
        _, creada = MembresiaDocente.objects.get_or_create(docente=docente, catedra=catedra)
        if creada:
            self.creados += 1
        cursada, creada = Cursada.objects.get_or_create(catedra=catedra, periodo="PRUEBA")
        if creada:
            self.registrar(cursada)
        comisiones = []
        for numero in range(1, 6):
            comision, creada = Comision.objects.get_or_create(cursada=cursada, numero=numero)
            if creada:
                self.registrar(comision)
            comisiones.append(comision)
        for posicion, alumno in enumerate(alumnos):
            inscripcion, creada = Inscripcion.objects.get_or_create(
                alumno=alumno, cursada=cursada, fecha_baja__isnull=True,
                defaults={"comision": comisiones[posicion % len(comisiones)]},
            )
            if creada:
                self.registrar(inscripcion)
        self.crear_cronograma(cursada, comisiones)

    def crear_cronograma(self, cursada, comisiones):
        hoy = timezone.localdate()
        for numero in range(1, 4):
            fecha = hoy + timedelta(days=7 * numero)
            unidad, creada = Unidad.objects.get_or_create(
                cursada=cursada, numero=numero,
                defaults={"fecha_inicio": fecha, "fecha_fin": fecha + timedelta(days=6)},
            )
            if creada:
                self.registrar(unidad)
            for nombre_tipo in ("Práctico de prueba", "Taller de prueba"):
                tipo, creada = TipoActividad.objects.get_or_create(nombre=nombre_tipo)
                if creada:
                    self.registrar(tipo)
                actividad, creada = Actividad.objects.get_or_create(
                    unidad=unidad, tipo=tipo, nombre=f"{nombre_tipo} · Unidad {numero}",
                )
                if creada:
                    self.registrar(actividad)
                # La fecha de la unidad no cambia en una ejecución repetida.
                for posicion, comision in enumerate(comisiones):
                    inicio = timezone.make_aware(datetime.combine(
                        unidad.fecha_inicio + timedelta(days=posicion // 2),
                        time(8 + (posicion % 2) * 4),
                    ))
                    turno, creado = Turno.objects.get_or_create(
                        actividad=actividad, inicio=inicio,
                        defaults={"fin": inicio + timedelta(hours=2), "aula": f"Aula {posicion + 1}",
                                  "capacidad": 30, "limite_sct": 5},
                    )
                    if creado:
                        self.registrar(turno)
                    vinculo, creado = TurnoComision.objects.get_or_create(
                        turno=turno, comision=comision, defaults={"tipo_vinculo": "habitual"},
                    )
                    if creado:
                        self.creados += 1
