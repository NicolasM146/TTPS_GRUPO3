"""Pruebas del panel de alertas del sistema (RF25)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from SCT.models import (
    Actividad, CambioTransitorio, Catedra, Comision, Cursada, EventoAuditoria,
    Inscripcion, IntentoFallidoSCT, PerfilUsuario, TipoActividad, Turno,
    TurnoComision, Unidad,
)
from SCT.services import alertas as servicio


def crear_perfil(username, rol, nombre='Nombre', apellido='Apellido', legajo=None):
    usuario = get_user_model().objects.create_user(
        username=username, password='Clave-de-prueba-1', first_name=nombre,
        last_name=apellido, email=f'{username}@example.com',
    )
    return PerfilUsuario.objects.create(
        usuario=usuario, rol=rol, legajo=legajo, correo=f'{username}@example.com',
        email_confirmado_en=timezone.now(),
    )


class AlertasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = crear_perfil('admin_ale', 'administrador', 'Ada', 'Admin')
        cls.docente = crear_perfil('doc_ale', 'docente', 'Dora', 'Docente')
        cls.alumnos = [
            crear_perfil(f'alumno_ale{i}', 'alumno', f'Alumno{i}', 'Prueba', f'9300{i}/1')
            for i in range(1, 6)
        ]

        cls.catedra = Catedra.objects.create(nombre='Fisiología', codigo='T-ALE')
        cls.cursada = Cursada.objects.create(catedra=cls.catedra, periodo='2026')
        comisiones = {
            numero: Comision.objects.create(cursada=cls.cursada, numero=numero)
            for numero in range(1, 7)
        }
        cls.comisiones = comisiones

        hoy = timezone.localdate()
        cls.unidad = Unidad.objects.create(
            cursada=cls.cursada, numero=1, fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=90),
        )
        tipo = TipoActividad.objects.create(nombre='TP-ALE')

        def actividad(nombre):
            return Actividad.objects.create(unidad=cls.unidad, tipo=tipo, nombre=nombre)

        def turno(actividad, inicio, comision, capacidad, aula=None, **extra):
            creado = Turno.objects.create(
                actividad=actividad, inicio=inicio, fin=inicio + timedelta(hours=2),
                aula=aula or f'Aula {actividad.pk}-{inicio:%d%m}', capacidad=capacidad, **extra,
            )
            TurnoComision.objects.create(
                turno=creado, comision=comision, tipo_vinculo='habitual',
            )
            return creado

        ahora = timezone.now()
        futuro = ahora + timedelta(days=2)

        cls.act_fisico = actividad('TP con cupo físico justo')
        cls.turno_fisico = turno(cls.act_fisico, futuro, comisiones[1], 3)
        cls.turno_fisico_destino = turno(cls.act_fisico, futuro, comisiones[1], 20)

        cls.act_advertencia = actividad('TP con cupo físico por agotarse')
        cls.turno_advertencia = turno(cls.act_advertencia, futuro, comisiones[2], 4)

        cls.act_sct = actividad('TP con límite de SCT')
        cls.turno_base = turno(cls.act_sct, futuro, comisiones[3], 10)
        cls.turno_sct = turno(cls.act_sct, futuro, comisiones[3], 10, limite_sct=2)

        cls.act_horizonte = actividad('TP fuera del horizonte')
        cls.turno_horizonte = turno(
            cls.act_horizonte, ahora + timedelta(days=40), comisiones[1], 3,
        )

        cls.act_suspendida = actividad('TP suspendido')
        cls.turno_suspendido = turno(
            cls.act_suspendida, futuro, comisiones[1], 3, estado='suspendido',
        )

        cls.act_pasada = actividad('TP pasado')
        cls.turno_pasado = turno(
            cls.act_pasada, ahora - timedelta(days=2), comisiones[1], 1,
        )

        cls.act_reubicacion = actividad('TP con cambio pendiente')
        cls.turno_reubicacion_origen = turno(
            cls.act_reubicacion, futuro, comisiones[6], 10, aula='Aula R origen',
        )
        cls.turno_reubicacion_destino = turno(
            cls.act_reubicacion, futuro, comisiones[6], 10, aula='Aula R destino',
        )

        cls.inscripciones = {}
        for alumno, comision in zip(cls.alumnos[:2], [comisiones[1], comisiones[1]]):
            cls.inscripciones[alumno.pk] = Inscripcion.objects.create(
                alumno=alumno, cursada=cls.cursada, comision=comision,
            )
        for alumno in cls.alumnos[2:4]:
            cls.inscripciones[alumno.pk] = Inscripcion.objects.create(
                alumno=alumno, cursada=cls.cursada, comision=comisiones[2],
            )
        cls.inscripciones[cls.alumnos[4].pk] = Inscripcion.objects.create(
            alumno=cls.alumnos[4], cursada=cls.cursada, comision=comisiones[3],
        )

        cls.cambio_sct = CambioTransitorio.objects.create(
            inscripcion=cls.inscripciones[cls.alumnos[4].pk], actividad=cls.act_sct,
            turno_origen=cls.turno_base, turno_destino=cls.turno_sct, estado='activo',
        )
        cls.cambio_reubicacion = CambioTransitorio.objects.create(
            inscripcion=cls.inscripciones[cls.alumnos[0].pk], actividad=cls.act_reubicacion,
            turno_origen=cls.turno_reubicacion_origen,
            turno_destino=cls.turno_reubicacion_destino,
            estado='cancelado_admin', reubicacion_pendiente=True,
            motivo_cancelacion='Se suspendió el turno de origen',
            fecha_cancelacion=ahora - timedelta(days=1),
        )

    def _alertas_por_turno(self):
        return {alerta['turno'].pk: alerta for alerta in servicio.alertas_cupo()}

    def test_cupo_fisico_distingue_advertencia_y_critica(self):
        alertas = self._alertas_por_turno()
        critica = alertas[self.turno_fisico.pk]
        advertencia = alertas[self.turno_advertencia.pk]
        self.assertEqual(critica['nivel'], servicio.CRITICA)
        self.assertEqual(critica['motivos'][0]['tipo'], servicio.MOTIVO_CUPO_FISICO)
        self.assertEqual(critica['motivos'][0]['lugares'], 1)
        self.assertEqual(advertencia['nivel'], servicio.ADVERTENCIA)
        self.assertEqual(advertencia['motivos'][0]['lugares'], 2)

    def test_cupo_sct_usa_el_limite_configurado(self):
        alerta = self._alertas_por_turno()[self.turno_sct.pk]
        motivos = {motivo['tipo']: motivo for motivo in alerta['motivos']}
        self.assertEqual(alerta['nivel'], servicio.CRITICA)
        self.assertEqual(motivos[servicio.MOTIVO_CUPO_SCT]['lugares'], 1)
        self.assertNotIn(servicio.MOTIVO_CUPO_FISICO, motivos)

    def test_alertas_de_cupo_ignoran_pasados_suspendidos_y_fuera_de_horizonte(self):
        alertas = self._alertas_por_turno()
        for turno in (self.turno_pasado, self.turno_suspendido, self.turno_horizonte):
            self.assertNotIn(turno.pk, alertas)

    def test_alertas_de_cupo_se_desactivan_desde_la_configuracion(self):
        config = servicio.configuracion()
        config.cupo_fisico_activa = False
        config.cupo_sct_activa = False
        config.save()
        self.assertEqual(servicio.alertas_cupo(), [])

    def test_alerta_de_reubicacion_pendiente(self):
        pendientes = list(servicio.alertas_reubicacion())
        self.assertEqual(pendientes, [self.cambio_reubicacion])
        config = servicio.configuracion()
        config.reubicacion_activa = False
        config.save()
        self.assertEqual(list(servicio.alertas_reubicacion()), [])

    def test_intentos_recurrentes_se_agrupan_en_la_ventana(self):
        ahora = timezone.now()
        for _ in range(3):
            IntentoFallidoSCT.objects.create(
                alumno=self.alumnos[0], actividad=self.act_fisico,
                turno_destino=self.turno_fisico, catedra=self.catedra, motivo='sin_cupo',
            )
        IntentoFallidoSCT.objects.create(
            alumno=self.alumnos[1], actividad=self.act_fisico,
            turno_destino=self.turno_fisico, catedra=self.catedra, motivo='sin_cupo',
        )
        viejos = [
            IntentoFallidoSCT.objects.create(
                alumno=self.alumnos[0], actividad=self.act_advertencia,
                turno_destino=self.turno_advertencia, catedra=self.catedra,
                motivo='sin_cupo',
            )
            for _ in range(3)
        ]
        IntentoFallidoSCT.objects.filter(pk__in=[item.pk for item in viejos]).update(
            fecha=ahora - timedelta(hours=30),
        )

        filas = servicio.alertas_intentos()
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]['alumno_id'], self.alumnos[0].pk)
        self.assertEqual(filas[0]['actividad_id'], self.act_fisico.pk)
        self.assertEqual(filas[0]['intentos'], 3)

    def test_intentos_respetan_el_limite_configurado(self):
        for _ in range(2):
            IntentoFallidoSCT.objects.create(
                alumno=self.alumnos[0], actividad=self.act_fisico,
                turno_destino=self.turno_fisico, catedra=self.catedra, motivo='sin_cupo',
            )
        self.assertEqual(servicio.alertas_intentos(), [])
        config = servicio.configuracion()
        config.intentos_limite = 2
        config.save()
        self.assertEqual(len(servicio.alertas_intentos()), 1)

    def test_configuracion_es_una_fila_unica(self):
        primera = servicio.configuracion()
        segunda = servicio.configuracion()
        self.assertEqual(primera.pk, segunda.pk)
        self.assertEqual(primera.pk, 1)

    def test_panel_requiere_administracion(self):
        url = reverse('SCT:alertas')
        for perfil in (self.alumnos[0], self.docente):
            self.client.force_login(perfil.usuario)
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.admin.usuario)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_panel_muestra_los_tres_bloques(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:alertas'))
        self.assertContains(respuesta, 'Cupo al límite')
        self.assertContains(respuesta, 'pendientes de reubicación')
        self.assertContains(respuesta, 'Solicitudes fallidas recurrentes')
        self.assertContains(respuesta, 'Se suspendió el turno de origen')

    def test_panel_de_cupo_muestra_comisiones_afectadas(self):
        """RF25 habla de comisiones con cupo al límite, no solo del turno."""
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:alertas'))
        self.assertContains(respuesta, 'Comisiones')
        self.assertContains(respuesta, f'Comisiones {self.turno_fisico.comisiones.get().numero}')

    def test_panel_usa_acordeon_y_leyenda_de_tabla(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:alertas'))
        self.assertEqual(respuesta.content.decode().count('<details class="bloque-alertas"'), 3)
        self.assertEqual(respuesta.content.decode().count('tabla-con-leyenda'), 3)
        self.assertContains(respuesta, '>Sin casos<', count=1)

    def test_reubicacion_muestra_origen_y_destino(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(reverse('SCT:alertas'))
        self.assertContains(respuesta, 'Turno de origen')
        self.assertContains(respuesta, 'Turno de destino')
        self.assertContains(respuesta, 'Motivo y fecha')
        self.assertContains(respuesta, self.cambio_reubicacion.turno_origen.aula)
        self.assertContains(respuesta, self.cambio_reubicacion.turno_destino.aula)
        self.assertNotEqual(
            self.cambio_reubicacion.turno_origen.aula,
            self.cambio_reubicacion.turno_destino.aula,
        )

    def test_configuracion_deja_evento_de_auditoria(self):
        self.client.force_login(self.admin.usuario)
        datos = {
            'cupo_fisico_activa': 'on', 'cupo_fisico_advertencia': 4, 'cupo_fisico_critica': 1,
            'cupo_sct_activa': 'on', 'cupo_sct_advertencia': 3, 'cupo_sct_critica': 1,
            'reubicacion_activa': 'on',
            'intentos_activa': 'on', 'intentos_limite': 5, 'intentos_horas': 48,
            'horizonte_dias': 21,
        }
        self.client.post(reverse('SCT:alertas_configuracion'), datos)
        evento = EventoAuditoria.objects.get(operacion='RF25_configuracion')
        self.assertEqual(evento.actor, self.admin.usuario)
        self.assertEqual(evento.entidad, 'configuracionalertas')
        self.assertEqual(evento.antes['horizonte_dias'], 14)
        self.assertEqual(evento.despues['horizonte_dias'], 21)
        self.assertNotIn('id', evento.despues)

    def test_configuracion_invalida_no_deja_evento(self):
        self.client.force_login(self.admin.usuario)
        datos = {
            'cupo_fisico_activa': 'on', 'cupo_fisico_advertencia': 1, 'cupo_fisico_critica': 5,
            'cupo_sct_activa': 'on', 'cupo_sct_advertencia': 2, 'cupo_sct_critica': 1,
            'intentos_activa': 'on', 'intentos_limite': 3, 'intentos_horas': 24,
            'horizonte_dias': 14,
        }
        self.client.post(reverse('SCT:alertas_configuracion'), datos)
        self.assertFalse(
            EventoAuditoria.objects.filter(operacion='RF25_configuracion').exists()
        )

    def test_configuracion_guarda_los_cambios(self):
        self.client.force_login(self.admin.usuario)
        datos = {
            'cupo_fisico_activa': 'on', 'cupo_fisico_advertencia': 4, 'cupo_fisico_critica': 1,
            'cupo_sct_activa': 'on', 'cupo_sct_advertencia': 3, 'cupo_sct_critica': 1,
            'reubicacion_activa': 'on',
            'intentos_activa': 'on', 'intentos_limite': 5, 'intentos_horas': 48,
            'horizonte_dias': 21,
        }
        respuesta = self.client.post(reverse('SCT:alertas_configuracion'), datos)
        self.assertRedirects(respuesta, reverse('SCT:alertas'))
        config = servicio.configuracion()
        self.assertEqual(config.cupo_fisico_advertencia, 4)
        self.assertEqual(config.intentos_limite, 5)
        self.assertEqual(config.horizonte_dias, 21)

    def test_configuracion_rechaza_advertencia_menor_que_critica(self):
        self.client.force_login(self.admin.usuario)
        datos = {
            'cupo_fisico_activa': 'on', 'cupo_fisico_advertencia': 1, 'cupo_fisico_critica': 5,
            'cupo_sct_activa': 'on', 'cupo_sct_advertencia': 2, 'cupo_sct_critica': 1,
            'intentos_activa': 'on', 'intentos_limite': 3, 'intentos_horas': 24,
            'horizonte_dias': 14,
        }
        respuesta = self.client.post(reverse('SCT:alertas_configuracion'), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'La advertencia debe ser mayor o igual que el nivel crítico.')
        self.assertEqual(servicio.configuracion().cupo_fisico_critica, 1)
