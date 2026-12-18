from datetime import datetime, time, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from SCT.forms.academico import formulario
from SCT.models import (
    Actividad, AsignacionDocente, CambioTransitorio, Catedra, Comision,
    Cursada, EventoAuditoria, Inscripcion, MembresiaDocente, PerfilUsuario,
    Turno, TurnoComision, Unidad,
)
from SCT.services.academico import (
    _unidades_visibles, alcance, apertura_unidad, cronograma_alumno, cupos, eliminar_actividad,
    eliminar_turno, exigir_gestion, guardar, guardar_catedra, motivo_no_editar_turno,
    motivo_no_eliminar_turno,
)
from SCT.services.cambios import ventana_solicitud
from SCT.tests import RestriccionesSCTTests


class AcademicoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        RestriccionesSCTTests.setUpTestData.__func__(cls)
        cls.admin = cls.cuenta("admin", "administrador")
        cls.docente = cls.cuenta("docente", "docente")
        cls.alumno.usuario.is_active = True
        cls.alumno.usuario.save()
        cls.ajena = Catedra.objects.create(nombre="Cátedra ajena", codigo="AJENA")
        MembresiaDocente.objects.create(
            docente=cls.docente.perfilusuario, catedra=cls.cursada.catedra,
        )
        AsignacionDocente.objects.create(
            docente=cls.docente.perfilusuario, comision=cls.comision,
            unidad=cls.actividad.unidad, modalidad="fija",
        )
        inicio = timezone.localdate() + timedelta(days=3)
        unidad = cls.actividad.unidad
        unidad.fecha_inicio = inicio
        unidad.fecha_fin = inicio + timedelta(days=13)
        unidad.save()
        catedra = cls.cursada.catedra
        catedra.anticipacion_minutos = 60
        catedra.dias_apertura = 7
        catedra.limite_sct_por_defecto = 5
        catedra.save()
        for i, turno in enumerate(cls.turnos):
            turno.inicio = timezone.make_aware(datetime.combine(inicio + timedelta(days=i), time(10)))
            turno.fin = turno.inicio + timedelta(hours=2)
            turno.aula = f"Aula {i}"
            turno.save()
        TurnoComision.objects.create(turno=cls.turnos[0], comision=cls.comision, tipo_vinculo="habitual")

    @staticmethod
    def cuenta(nombre, rol):
        usuario = get_user_model().objects.create_user(nombre, password="clave-de-prueba-2026")
        PerfilUsuario.objects.create(usuario=usuario, rol=rol, correo=f"{nombre}@example.com")
        return usuario

    def test_formulario_turno_no_muestra_opcion_vacia_en_comisiones(self):
        form = formulario("turnos")(
            instance=Turno(es_recuperacion=False),
            user=self.docente,
            catedra=self.cursada.catedra,
        )
        etiquetas = [str(etiqueta) for _, etiqueta in form.fields["comisiones"].choices]
        self.assertNotIn("Seleccionar una opción", etiquetas)
        self.assertTrue(form.fields["comisiones"].queryset.exists())

    def test_gestion_requiere_rol_y_el_alumno_entra_al_cronograma(self):
        for usuario in (AnonymousUser(), self.alumno.usuario):
            with self.assertRaises(PermissionDenied):
                exigir_gestion(usuario, "turnos")
        self.client.force_login(self.alumno.usuario)
        self.assertRedirects(self.client.get(reverse("SCT:inicio")), reverse("SCT:cronograma"))
        comision_destino = Comision.objects.create(cursada=self.cursada, numero=3)
        TurnoComision.objects.create(turno=self.turnos[1], comision=comision_destino)
        cronograma = self.client.get(reverse("SCT:cronograma"))
        self.assertEqual(cronograma.status_code, 200)
        self.assertContains(cronograma, "Hola,")
        self.assertContains(cronograma, self.alumno.legajo)
        self.assertContains(cronograma, 'id="confirmar-transaccion"')
        self.assertContains(cronograma, 'data-confirmacion-titulo="¿Solicitar este cambio de turno?"')
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("SCT:inicio")), reverse("SCT:usuarios"))

    def test_superusuario_sin_perfil_no_recibe_permisos(self):
        tecnico = get_user_model().objects.create_superuser("root", "root@example.com", "clave-prueba")
        self.client.force_login(tecnico)
        self.assertEqual(self.client.get(reverse("SCT:inicio")).status_code, 403)

    def test_docente_no_puede_abrir_ni_editar_catedra_ajena(self):
        self.assertFalse(alcance(self.docente, Catedra).filter(pk=self.ajena.pk).exists())
        datos = {
            "nombre": "Cambio ajeno", "codigo": self.ajena.codigo,
            "anticipacion_minutos": 60, "dias_apertura": 7, "limite_sct_por_defecto": 3,
        }
        form = formulario("catedras")(datos, instance=self.ajena, user=self.docente)
        with self.assertRaises(Catedra.DoesNotExist):
            guardar(self.docente, "catedras", form)
        self.ajena.refresh_from_db()
        self.assertEqual(self.ajena.nombre, "Cátedra ajena")
        datos["codigo"] = "NUEVA"
        form_nuevo = formulario("catedras")(datos, user=self.docente)
        with self.assertRaises(PermissionDenied):
            guardar(self.docente, "catedras", form_nuevo)

    def test_politica_se_guarda_y_audita(self):
        catedra = self.cursada.catedra
        form = formulario("catedras")({
            "nombre": catedra.nombre, "codigo": catedra.codigo,
            "anticipacion_minutos": 90, "dias_apertura": 8, "limite_sct_por_defecto": 3,
        }, instance=catedra, user=self.docente)
        guardar_catedra(self.docente, form)
        catedra.refresh_from_db()
        self.assertEqual(catedra.anticipacion_minutos, 90)
        evento = EventoAuditoria.objects.get(operacion="RF02")
        self.assertEqual(evento.actor, self.docente)
        self.assertEqual(evento.despues["anticipacion_minutos"], 90)
        self.assertFalse(EventoAuditoria.objects.filter(operacion="editar_catedra").exists())

    def test_editar_solo_identidad_no_emite_rf02(self):
        catedra = self.cursada.catedra
        form = formulario("catedras")({
            "nombre": "Cátedra renombrada", "codigo": catedra.codigo,
            "anticipacion_minutos": catedra.anticipacion_minutos,
            "dias_apertura": catedra.dias_apertura,
            "limite_sct_por_defecto": catedra.limite_sct_por_defecto,
        }, instance=catedra, user=self.docente)
        guardar_catedra(self.docente, form)
        eventos = EventoAuditoria.objects.filter(entidad="catedra", entidad_id=catedra.pk)
        self.assertTrue(eventos.filter(operacion="editar_catedra").exists())
        self.assertFalse(eventos.filter(operacion="RF02").exists())

    def test_editar_identidad_y_politica_emite_dos_eventos(self):
        catedra = self.cursada.catedra
        form = formulario("catedras")({
            "nombre": "Cátedra renombrada", "codigo": "NUEVO",
            "anticipacion_minutos": 120, "dias_apertura": 9, "limite_sct_por_defecto": 2,
        }, instance=catedra, user=self.docente)
        guardar_catedra(self.docente, form)
        eventos = EventoAuditoria.objects.filter(entidad="catedra", entidad_id=catedra.pk)
        self.assertTrue(eventos.filter(operacion="editar_catedra").exists())
        self.assertTrue(eventos.filter(operacion="RF02").exists())

    def test_crear_catedra_no_emite_rf02(self):
        form = formulario("catedras")({
            "nombre": "Nueva cátedra", "codigo": "NUEVA",
            "anticipacion_minutos": 30, "dias_apertura": 5, "limite_sct_por_defecto": 2,
        }, user=self.admin)
        catedra = guardar_catedra(self.admin, form)
        eventos = EventoAuditoria.objects.filter(entidad="catedra", entidad_id=catedra.pk)
        self.assertTrue(eventos.filter(operacion="crear_catedra").exists())
        self.assertFalse(eventos.filter(operacion="RF02").exists())

    def test_turno_habitual_conserva_codigo_generico(self):
        comision = Comision.objects.create(cursada=self.cursada, numero=99)
        form = formulario("turnos")(
            self.datos_turno(capacidad=30, comisiones=[comision.pk]), user=self.docente,
        )
        turno = guardar(self.docente, "turnos", form)
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="alta_academica", entidad="turno", entidad_id=turno.pk,
        ).exists())

    def datos_turno(self, **cambios):
        inicio = self.turnos[0].inicio + timedelta(days=4)
        datos = dict(actividad=self.actividad.pk, dia=inicio.strftime("%Y-%m-%d"),
                     hora_inicio=inicio.strftime("%H:%M"),
                     hora_fin=(inicio + timedelta(hours=2)).strftime("%H:%M"),
                     aula="Nueva aula", capacidad=5, comisiones=[self.comision.pk])
        datos.update(cambios)
        return datos

    def test_recuperacion_restringida_desde_formulario(self):
        self.client.force_login(self.docente)
        url = reverse(
            "SCT:materia_recuperacion_nuevo",
            args=[self.cursada.catedra.pk],
        ) + f"?actividad={self.actividad.pk}"
        respuesta = self.client.post(url, self.datos_turno())
        self.assertEqual(
            respuesta.status_code, 302,
            respuesta.context["formulario"].errors if respuesta.context else "",
        )
        turno = Turno.objects.get(aula="Nueva aula")
        self.assertTrue(turno.es_recuperacion)
        self.assertEqual(turno.turnocomision_set.get().tipo_vinculo, "habilitada")
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="RF23", entidad="turno", entidad_id=turno.pk,
        ).exists())

    def test_alta_dedicada_no_muestra_casilla_y_separa_turnos(self):
        recuperacion = Turno.objects.create(
            actividad=self.actividad,
            inicio=self.turnos[0].inicio + timedelta(days=5),
            fin=self.turnos[0].fin + timedelta(days=5),
            aula="Aula de recuperación",
            capacidad=5,
            es_recuperacion=True,
        )
        TurnoComision.objects.create(
            turno=recuperacion,
            comision=self.comision,
            tipo_vinculo=TurnoComision.Vinculo.HABILITADA,
        )

        self.client.force_login(self.docente)
        detalle = self.client.get(reverse(
            "SCT:materia_detalle", args=[self.cursada.catedra.pk],
        ))
        self.assertContains(detalle, "Aula 0")
        self.assertContains(detalle, "Aula de recuperación")
        self.assertContains(detalle, "turno-fila--recuperacion")
        self.assertContains(detalle, "Recuperación")
        self.assertNotContains(detalle, "Nuevo turno de recuperación")
        self.assertNotContains(detalle, "Nueva actividad")
        self.assertNotContains(detalle, "Nuevo turno")

        alta = self.client.get(reverse(
            "SCT:materia_recuperacion_nuevo",
            args=[self.cursada.catedra.pk],
        ), {"actividad": self.actividad.pk})
        self.assertEqual(alta.status_code, 200)
        self.assertNotIn("es_recuperacion", alta.context["formulario"].fields)

        alta_comun = self.client.get(reverse(
            "SCT:materia_recurso_nuevo",
            args=[self.cursada.catedra.pk, "turnos"],
        ), {"actividad": self.actividad.pk})
        self.assertEqual(alta_comun.status_code, 200)
        self.assertNotIn("es_recuperacion", alta_comun.context["formulario"].fields)

    def test_admin_puede_editar_nombre_de_cursada_desde_detalle(self):
        self.client.force_login(self.admin)
        url = reverse(
            "SCT:materia_recurso_editar",
            args=[self.cursada.catedra.pk, "cursadas", self.cursada.pk],
        )

        respuesta = self.client.post(url, {"periodo": "Cursada 2026"})

        self.assertEqual(respuesta.status_code, 302)
        self.cursada.refresh_from_db()
        self.assertEqual(self.cursada.periodo, "Cursada 2026")
        detalle = self.client.get(reverse(
            "SCT:materia_detalle", args=[self.cursada.catedra.pk],
        ))
        self.assertContains(detalle, "Editar cursada")

    def test_formulario_unidad_ofrece_limites_opcionales_heredables_de_catedra(self):
        form = formulario("unidades")(user=self.admin)

        self.assertEqual(
            form.fields["anticipacion_minutos_sct"].label,
            "Minutos antes de la clase para cancelar un SCT (opcional)",
        )
        self.assertEqual(
            form.fields["dias_anticipacion_visualizacion"].label,
            "Días de anticipación para visualizar la unidad y habilitar SCT (opcional)",
        )
        self.assertIn("Si no se completa, se usa el valor de la cátedra", form.fields["anticipacion_minutos_sct"].help_text)
        self.assertIn("Si no se completa, se usa el valor de la cátedra", form.fields["dias_anticipacion_visualizacion"].help_text)
        self.assertNotIn("apertura_sct", form.fields)
        self.assertNotIn("cierre_sct", form.fields)

    def test_politica_opcional_de_unidad_sobrescribe_la_de_catedra(self):
        unidad = self.actividad.unidad
        unidad.dias_anticipacion_visualizacion = 14
        unidad.anticipacion_minutos_sct = 15
        unidad.save()
        catedra = unidad.cursada.catedra

        apertura = apertura_unidad(catedra, unidad)
        ventana = ventana_solicitud(catedra, unidad, self.turnos[0])

        self.assertEqual(
            apertura,
            timezone.make_aware(datetime.combine(unidad.fecha_inicio, time.min)) - timedelta(days=14),
        )
        self.assertEqual(ventana[1], self.turnos[0].inicio)

    def test_politica_de_unidad_vacia_hereda_de_catedra(self):
        unidad = self.actividad.unidad
        catedra = unidad.cursada.catedra

        apertura = apertura_unidad(catedra, unidad)
        ventana = ventana_solicitud(catedra, unidad, self.turnos[0])

        self.assertEqual(
            apertura,
            timezone.make_aware(datetime.combine(unidad.fecha_inicio, time.min)) - timedelta(days=7),
        )
        self.assertEqual(ventana[1], self.turnos[0].inicio)

    def test_detalle_pagina_cursadas_con_las_mas_nuevas_primero(self):
        catedra = self.cursada.catedra
        creadas = [
            Cursada.objects.create(catedra=catedra, periodo=periodo)
            for periodo in ("2020", "2021", "2022", "2023", "2024")
        ]
        mas_nueva = Cursada.objects.create(catedra=catedra, periodo="2023 - nueva")
        ordenadas = [mas_nueva, *reversed(creadas), self.otra_cursada, self.cursada]
        self.client.force_login(self.admin)

        primera = self.client.get(reverse("SCT:materia_detalle", args=[catedra.pk]))
        segunda = self.client.get(
            reverse("SCT:materia_detalle", args=[catedra.pk]), {"pagina": 2},
        )

        self.assertEqual(primera.context["pagina"].paginator.num_pages, 2)
        self.assertEqual(
            [item["obj"].pk for item in primera.context["estructura"]],
            [c.pk for c in ordenadas[:5]],
        )
        self.assertEqual(
            [item["obj"].pk for item in segunda.context["estructura"]],
            [c.pk for c in ordenadas[5:]],
        )

    def test_formulario_comun_ignora_intento_de_marcar_recuperacion(self):
        comision = Comision.objects.create(cursada=self.cursada, numero=99)
        self.client.force_login(self.admin)
        url = reverse(
            "SCT:materia_recurso_nuevo",
            args=[self.cursada.catedra.pk, "turnos"],
        ) + f"?actividad={self.actividad.pk}"
        datos = self.datos_turno(
            aula="Aula ordinaria",
            capacidad=50,
            comisiones=[comision.pk],
            es_recuperacion="on",
        )

        respuesta = self.client.post(url, datos)

        self.assertEqual(
            respuesta.status_code, 302,
            respuesta.context["formulario"].errors if respuesta.context else "",
        )
        turno = Turno.objects.get(aula="Aula ordinaria")
        self.assertFalse(turno.es_recuperacion)
        self.assertEqual(turno.turnocomision_set.get().tipo_vinculo, "habitual")

    def test_turno_rechaza_comision_de_otra_cursada(self):
        comision = Comision.objects.create(cursada=self.otra_cursada, numero=3)
        form = formulario("turnos")(self.datos_turno(comisiones=[comision.pk]), user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn("comisiones", form.errors)

    def test_no_se_puede_inyectar_catedra_ajena_en_formulario(self):
        cursada = Cursada.objects.create(catedra=self.ajena, periodo="2026")
        form = formulario("unidades")({
            "cursada": cursada.pk, "numero": 1, "fecha_inicio": "2026-11-20", "fecha_fin": "2026-12-01",
        }, user=self.docente)
        self.assertFalse(form.is_valid())
        self.assertIn("cursada", form.errors)

    def test_rechaza_solapamiento_de_aula(self):
        inicio = timezone.localtime(self.turnos[0].inicio)
        fin = timezone.localtime(self.turnos[0].fin)
        datos = self.datos_turno(
            dia=inicio.strftime("%Y-%m-%d"), hora_inicio=inicio.strftime("%H:%M"),
            hora_fin=fin.strftime("%H:%M"), aula="Aula 0")
        form = formulario("turnos")(datos, user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn("aula", form.errors)

    def test_rechaza_horario_invertido_y_capacidad_insuficiente(self):
        datos = self.datos_turno(hora_fin="08:00", capacidad=0)
        form = formulario("turnos")(datos, user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn("hora_fin", form.errors)
        self.assertIn("capacidad", form.errors)

    def test_cronograma_muestra_docente_asignado_y_omite_si_no_hay(self):
        self.docente.first_name = "Dora"
        self.docente.last_name = "Docente"
        self.docente.save(update_fields=["first_name", "last_name"])
        filas = {fila["turno"].pk: fila for fila in cronograma_alumno(self.alumno.usuario)}
        self.assertEqual(filas[self.turnos[0].pk]["docentes"], ["Dora Docente"])
        self.assertEqual(filas[self.turnos[1].pk]["docentes"], [])
        self.client.force_login(self.alumno.usuario)
        respuesta = self.client.get(reverse("SCT:cronograma"))
        self.assertContains(respuesta, "Docente: Dora Docente")

    def test_solo_alumno_autorizado_ve_recuperacion(self):
        turno = self.turnos[1]
        turno.es_recuperacion = True
        turno.save()
        otra = Comision.objects.create(cursada=self.cursada, numero=3)
        enlace = TurnoComision.objects.create(turno=turno, comision=otra, tipo_vinculo="habilitada")
        visibles = lambda: [f["turno"].pk for f in cronograma_alumno(self.alumno.usuario)]
        self.assertNotIn(turno.pk, visibles())
        enlace.comision = self.comision
        enlace.save()
        self.assertIn(turno.pk, visibles())

    def test_ventana_y_estado_del_cronograma(self):
        unidad = self.actividad.unidad
        unidad.apertura_sct = timezone.now() + timedelta(days=10)
        unidad.save()
        self.assertFalse(any(f["habilitado"] for f in cronograma_alumno(self.alumno.usuario)))
        unidad.apertura_sct = timezone.now() - timedelta(days=1)
        unidad.save()
        self.assertTrue(any(f["habilitado"] for f in cronograma_alumno(self.alumno.usuario)))
        self.actividad.estado = "cancelado"
        self.actividad.save()
        self.assertEqual(cronograma_alumno(self.alumno.usuario), [])

    def test_la_unidad_siguiente_se_muestra_el_dia_de_cierre(self):
        hoy = timezone.localdate()
        unidad = self.actividad.unidad
        unidad.fecha_inicio, unidad.fecha_fin = hoy - timedelta(days=6), hoy
        unidad.save(update_fields=["fecha_inicio", "fecha_fin"])
        siguiente = Unidad.objects.create(
            cursada=self.cursada, numero=2,
            fecha_inicio=hoy + timedelta(days=1), fecha_fin=hoy + timedelta(days=7),
        )
        tercera = Unidad.objects.create(
            cursada=self.cursada, numero=3,
            fecha_inicio=hoy + timedelta(days=8), fecha_fin=hoy + timedelta(days=14),
        )
        actividad = Actividad.objects.create(
            unidad=siguiente, tipo=self.actividad.tipo, nombre="Práctica de la segunda unidad",
        )
        destinos = [
            Comision.objects.create(cursada=self.cursada, numero=numero) for numero in (3, 4)
        ]
        for comision in (self.comision, *destinos):
            turno = Turno.objects.create(
                actividad=actividad, inicio=self.turnos[0].inicio, fin=self.turnos[0].fin,
                aula=f"Aula de la segunda unidad {comision.numero}", capacidad=10,
            )
            TurnoComision.objects.create(turno=turno, comision=comision, tipo_vinculo="habitual")

        self.client.force_login(self.alumno.usuario)
        url = reverse("SCT:cronograma")
        cierre = timezone.make_aware(datetime.combine(hoy, time.min))
        with patch("SCT.services.academico.timezone.now", return_value=cierre - timedelta(minutes=1)):
            respuesta = self.client.get(url, {"unidad": siguiente.pk})
        self.assertContains(respuesta, self.actividad.nombre)
        self.assertContains(respuesta, actividad.nombre)

        with patch("SCT.services.academico.timezone.now", return_value=cierre):
            respuesta = self.client.get(url)
            filtrada = self.client.get(url, {"destino": 3})
        self.assertContains(respuesta, f'<h2 id="unidad-{unidad.pk}">Unidad 1</h2>', html=True)
        self.assertContains(respuesta, f'<h2 id="unidad-{siguiente.pk}">Unidad 2</h2>', html=True)
        self.assertNotContains(respuesta, f'id="unidad-{tercera.pk}"')
        self.assertContains(respuesta, actividad.nombre)
        self.assertContains(respuesta, "Turnos alternativos (2)")
        self.assertNotContains(respuesta, 'name="unidad"')
        self.assertContains(filtrada, "Aula de la segunda unidad 3")
        self.assertNotContains(filtrada, "Aula de la segunda unidad 4")
        self.assertContains(filtrada, "Tu turno habitual")

        with patch("SCT.services.academico.timezone.now", return_value=cierre + timedelta(days=7)):
            respuesta = self.client.get(url)
        self.assertNotContains(respuesta, f'id="unidad-{unidad.pk}"')
        self.assertContains(respuesta, f'<h2 id="unidad-{siguiente.pk}">Unidad 2</h2>', html=True)
        self.assertContains(respuesta, f'<h2 id="unidad-{tercera.pk}">Unidad 3</h2>', html=True)

    def test_unidad_se_visualiza_desde_apertura_y_se_oculta_despues_de_finalizar(self):
        hoy = timezone.localdate()
        anterior = self.actividad.unidad
        anterior.fecha_inicio = hoy - timedelta(days=14)
        anterior.fecha_fin = hoy - timedelta(days=1)
        anterior.save(update_fields=["fecha_inicio", "fecha_fin"])
        inicio = hoy + timedelta(days=30)
        siguiente = Unidad.objects.create(
            cursada=self.cursada, numero=2,
            fecha_inicio=inicio, fecha_fin=inicio + timedelta(days=14),
        )
        self.cursada.catedra.dias_apertura = 30
        self.cursada.catedra.save(update_fields=["dias_apertura"])
        apertura = timezone.make_aware(datetime.combine(inicio - timedelta(days=30), time.min))

        with patch("SCT.services.academico.timezone.now", return_value=apertura - timedelta(seconds=1)):
            self.assertNotIn(siguiente, _unidades_visibles([self.cursada.pk], apertura - timedelta(seconds=1)))
        with patch("SCT.services.academico.timezone.now", return_value=apertura):
            visibles = _unidades_visibles([self.cursada.pk], apertura)
        self.assertEqual([unidad.pk for unidad in visibles], [siguiente.pk])

        fin = timezone.make_aware(datetime.combine(siguiente.fecha_fin, time.max))
        with patch("SCT.services.academico.timezone.now", return_value=fin):
            self.assertIn(siguiente, _unidades_visibles([self.cursada.pk], fin))
        dia_siguiente = fin + timedelta(microseconds=1)
        with patch("SCT.services.academico.timezone.now", return_value=dia_siguiente):
            self.assertNotIn(siguiente, _unidades_visibles([self.cursada.pk], dia_siguiente))

    def test_unidad_anterior_conserva_turnos_pasados_y_reprogramados(self):
        unidad = self.actividad.unidad
        hoy = timezone.localdate()
        unidad.fecha_inicio, unidad.fecha_fin = hoy - timedelta(days=16), hoy - timedelta(days=2)
        unidad.save(update_fields=["fecha_inicio", "fecha_fin"])
        siguiente = Unidad.objects.create(
            cursada=self.cursada, numero=2, fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=14),
        )
        pasado = self.turnos[1]
        pasado.inicio = timezone.now() - timedelta(days=4)
        pasado.fin = pasado.inicio + timedelta(hours=2)
        pasado.save(update_fields=["inicio", "fin"])

        self.client.force_login(self.alumno.usuario)
        url = reverse("SCT:cronograma")
        respuesta = self.client.get(url)
        bloques = {bloque["unidad"].pk: list(bloque["actividades"]) for bloque in respuesta.context["bloques_unidades"]}
        self.assertEqual(bloques[unidad.pk][0]["habituales"][0]["turno"], self.turnos[0])
        fila_pasada = bloques[unidad.pk][0]["alternativos"][0]
        self.assertEqual(fila_pasada["turno"], pasado)
        self.assertFalse(fila_pasada["habilitado"])
        self.assertEqual(fila_pasada["disponibles"], 0)
        self.assertContains(respuesta, "Turno pasado")
        self.assertEqual(bloques[siguiente.pk], [])
        self.assertContains(respuesta, "No hay turnos para esta unidad")

    def test_parametro_de_unidad_no_expone_otra_cursada(self):
        unidad = Unidad.objects.create(
            cursada=self.otra_cursada, numero=99, fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=14),
        )
        self.client.force_login(self.alumno.usuario)
        respuesta = self.client.get(
            reverse("SCT:cronograma"), {"cursada": self.cursada.pk, "unidad": unidad.pk},
        )
        self.assertContains(respuesta, "Tu turno habitual")
        self.assertNotContains(respuesta, f'id="unidad-{unidad.pk}"')

    def test_cupos_descuentan_salidas_y_agregan_entradas(self):
        self.assertEqual(cupos(self.turnos[0])[0], 9)
        CambioTransitorio.objects.create(
            inscripcion=self.inscripcion, actividad=self.actividad,
            turno_origen=self.turnos[0], turno_destino=self.turnos[1],
        )
        self.assertEqual(cupos(self.turnos[0])[0], 10)
        self.assertEqual(cupos(self.turnos[1])[0], 9)

    def test_baja_conserva_historia(self):
        self.assertEqual(self.actividad.estado, "habilitado")
        eliminar_actividad(self.admin, self.actividad.pk)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "cancelado")
        self.assertTrue(EventoAuditoria.objects.filter(operacion="RF09.2").exists())

    def test_actividad_con_sct_no_se_elimina(self):
        CambioTransitorio.objects.create(
            inscripcion=self.inscripcion, actividad=self.actividad,
            turno_origen=self.turnos[0], turno_destino=self.turnos[1],
        )
        with self.assertRaisesMessage(ValidationError, "La actividad tiene SCT vinculados"):
            eliminar_actividad(self.admin, self.actividad.pk)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "habilitado")

    def test_baja_rechaza_a_un_alumno(self):
        with self.assertRaises(PermissionDenied):
            eliminar_actividad(self.alumno.usuario, self.actividad.pk)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, "habilitado")

    def test_rutas_de_las_pantallas_de_gestion_eliminadas(self):
        self.client.force_login(self.admin)
        for ruta in (
            "/academico/turnos/", "/academico/turnos/crear/",
            f"/academico/turnos/{self.turnos[0].pk}/",
            f"/academico/actividad/{self.actividad.pk}/baja/",
        ):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 404)
                self.assertEqual(self.client.post(ruta).status_code, 404)

    def test_editar_actividad_con_sct_no_modifica_ni_audita(self):
        CambioTransitorio.objects.create(
            inscripcion=self.inscripcion, actividad=self.actividad,
            turno_origen=self.turnos[0], turno_destino=self.turnos[1],
        )
        form = formulario("actividades")({
            "nombre": "Nombre nuevo", "unidad": self.actividad.unidad_id, "tipo": self.actividad.tipo_id,
        }, instance=self.actividad, user=self.admin)
        with self.assertRaisesMessage(ValidationError, "tiene SCT vinculados"):
            guardar(self.admin, "actividades", form)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.nombre, "TP 1")
        self.assertFalse(EventoAuditoria.objects.exists())

    def test_editar_turno_desde_listado_guarda_y_muestra_resultado(self):
        self.client.force_login(self.docente)
        url = reverse(
            "SCT:materia_recurso_editar",
            args=[self.cursada.catedra.pk, "turnos", self.turnos[0].pk],
        ) + "?volver=listado"

        respuesta = self.client.post(
            url,
            self.datos_turno(aula="Aula actualizada"),
        )

        self.assertRedirects(
            respuesta, reverse("SCT:docente_turnos"), fetch_redirect_response=False,
        )
        self.turnos[0].refresh_from_db()
        self.assertEqual(self.turnos[0].aula, "Aula actualizada")
        self.assertEqual(
            self.turnos[0].turnocomision_set.get().tipo_vinculo,
            TurnoComision.Vinculo.HABITUAL,
        )
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="edicion_academica", entidad="turno", entidad_id=self.turnos[0].pk,
        ).exists())
        listado = self.client.get(reverse("SCT:docente_turnos"))
        self.assertContains(listado, "Turno actualizado correctamente.")
        self.assertContains(
            listado,
            reverse("SCT:materia_turno_eliminar", args=[
                self.cursada.catedra.pk, self.turnos[0].pk,
            ]),
        )

    def test_editar_turno_ofrece_suspender_y_cancelar_con_modales(self):
        self.client.force_login(self.docente)
        url = reverse(
            "SCT:materia_recurso_editar",
            args=[self.cursada.catedra.pk, "turnos", self.turnos[0].pk],
        ) + "?volver=listado"

        pantalla = self.client.get(url)

        self.assertContains(pantalla, "formulario-gestion--turno")
        self.assertContains(pantalla, "Estado del turno")
        self.assertContains(pantalla, "Suspender turno")
        self.assertContains(pantalla, "Cancelar turno")
        self.assertContains(pantalla, "boton--advertencia-solid")
        self.assertContains(pantalla, "boton--peligro-solid")
        self.assertContains(pantalla, 'data-confirmacion-tono="advertencia"')
        self.assertContains(pantalla, 'data-confirmacion-tono="peligro"')
        self.assertContains(pantalla, 'data-confirmacion-modal="true"')

        respuesta = self.client.post(url, {
            "accion_estado": "suspendido",
            "motivo_estado": "Paro docente",
            "volver": "listado",
        })

        self.assertRedirects(
            respuesta, reverse("SCT:docente_turnos"), fetch_redirect_response=False,
        )
        self.turnos[0].refresh_from_db()
        self.assertEqual(self.turnos[0].estado, "suspendido")
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="RF10", entidad="turno", entidad_id=self.turnos[0].pk,
        ).exists())
        pantalla_suspendido = self.client.get(url)
        self.assertNotContains(pantalla_suspendido, "Suspender turno")
        self.assertContains(pantalla_suspendido, "Cancelar turno")

    def test_editar_turno_exige_motivo_al_cambiar_estado(self):
        self.client.force_login(self.docente)
        url = reverse(
            "SCT:materia_recurso_editar",
            args=[self.cursada.catedra.pk, "turnos", self.turnos[0].pk],
        )
        respuesta = self.client.post(url, {"accion_estado": "cancelado", "motivo_estado": "  "})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Indicá el motivo del cambio de estado.")
        self.turnos[0].refresh_from_db()
        self.assertEqual(self.turnos[0].estado, "habilitado")

    def test_guarda_turno_sin_modificar_su_estado(self):
        self.client.force_login(self.docente)
        url = reverse(
            "SCT:materia_recurso_editar",
            args=[self.cursada.catedra.pk, "turnos", self.turnos[0].pk],
        )
        respuesta = self.client.post(url, self.datos_turno(aula="Aula estado intacto"))
        self.assertEqual(respuesta.status_code, 302)
        self.turnos[0].refresh_from_db()
        self.assertEqual(self.turnos[0].aula, "Aula estado intacto")
        self.assertEqual(self.turnos[0].estado, "habilitado")

    def test_editar_turno_con_sct_en_cualquier_estado_se_rechaza(self):
        for estado in CambioTransitorio.Estado.values:
            with self.subTest(estado=estado):
                cambio = CambioTransitorio.objects.create(
                    inscripcion=self.inscripcion, actividad=self.actividad,
                    turno_origen=self.turnos[0], turno_destino=self.turnos[1], estado=estado,
                )
                form = formulario("turnos")(
                    self.datos_turno(aula=f"Aula {estado}"),
                    instance=Turno.objects.get(pk=self.turnos[0].pk), user=self.admin,
                )
                with self.assertRaisesMessage(ValidationError, "SCT vinculados"):
                    guardar(self.admin, "turnos", form)
                self.assertIsNotNone(motivo_no_editar_turno(self.turnos[0]))
                cambio.delete()

    def test_no_cambia_comisiones_de_turno_con_regulares_esperados(self):
        nueva = Comision.objects.create(cursada=self.cursada, numero=99)
        form = formulario("turnos")(
            self.datos_turno(comisiones=[nueva.pk]),
            instance=self.turnos[0], user=self.admin,
        )

        with self.assertRaisesMessage(ValidationError, "estudiantes regulares esperados"):
            guardar(self.admin, "turnos", form)

        self.turnos[0].refresh_from_db()
        self.assertEqual(list(self.turnos[0].comisiones.values_list("pk", flat=True)), [self.comision.pk])
        self.assertFalse(EventoAuditoria.objects.exists())

    def test_no_reprograma_turno_futuro_a_una_fecha_pasada(self):
        unidad = self.actividad.unidad
        unidad.fecha_inicio = timezone.localdate() - timedelta(days=5)
        unidad.save(update_fields=["fecha_inicio"])
        datos = self.datos_turno(
            dia=(timezone.localdate() - timedelta(days=1)).isoformat(),
        )
        form = formulario("turnos")(
            datos,
            instance=Turno.objects.get(pk=self.turnos[0].pk), user=self.admin,
        )

        with self.assertRaisesMessage(ValidationError, "La nueva fecha del turno debe ser futura"):
            guardar(self.admin, "turnos", form)

        self.turnos[0].refresh_from_db()
        self.assertGreater(self.turnos[0].inicio, timezone.now())
        self.assertFalse(EventoAuditoria.objects.exists())

    def test_turno_de_recuperacion_puede_editarse_sin_perder_vinculo_habilitado(self):
        recuperacion = Turno.objects.create(
            actividad=self.actividad, inicio=self.turnos[0].inicio + timedelta(days=2),
            fin=self.turnos[0].fin + timedelta(days=2), aula="Aula recuperación",
            capacidad=5, es_recuperacion=True,
        )
        TurnoComision.objects.create(
            turno=recuperacion, comision=self.comision,
            tipo_vinculo=TurnoComision.Vinculo.HABILITADA,
        )
        form = formulario("turnos")(
            self.datos_turno(aula="Aula recuperación editada"),
            instance=recuperacion, user=self.admin,
        )

        guardado = guardar(self.admin, "turnos", form)

        self.assertTrue(guardado.es_recuperacion)
        self.assertEqual(
            guardado.turnocomision_set.get().tipo_vinculo,
            TurnoComision.Vinculo.HABILITADA,
        )
        self.assertTrue(EventoAuditoria.objects.filter(
            operacion="RF23", entidad="turno", entidad_id=recuperacion.pk,
        ).exists())

    def test_no_elimina_turno_con_regulares_esperados_y_explica_motivo(self):
        motivo = motivo_no_eliminar_turno(self.turnos[0])

        self.assertEqual(motivo, "El turno tiene estudiantes regulares esperados; no se puede eliminar.")
        self.client.force_login(self.admin)
        url = reverse(
            "SCT:materia_turno_eliminar",
            args=[self.cursada.catedra.pk, self.turnos[0].pk],
        )
        confirmacion = self.client.get(url)
        self.assertContains(confirmacion, "estudiantes regulares esperados")
        self.assertNotContains(confirmacion, "Eliminar turno</button>")
        rechazo = self.client.post(url)
        self.assertContains(rechazo, "estudiantes regulares esperados")
        with self.assertRaisesMessage(ValidationError, "estudiantes regulares esperados"):
            eliminar_turno(self.admin, self.turnos[0].pk)
        self.assertTrue(Turno.objects.filter(pk=self.turnos[0].pk).exists())
        self.assertFalse(EventoAuditoria.objects.exists())

    def test_elimina_turno_vacio_desde_confirmacion_y_audita(self):
        self.client.force_login(self.admin)
        url = reverse(
            "SCT:materia_turno_eliminar",
            args=[self.cursada.catedra.pk, self.turnos[1].pk],
        )

        confirmacion = self.client.get(url)
        self.assertEqual(confirmacion.status_code, 200)
        self.assertContains(confirmacion, "¿Confirmás?")
        respuesta = self.client.post(url)

        self.assertRedirects(
            respuesta, reverse("SCT:docente_turnos"), fetch_redirect_response=False,
        )
        self.assertFalse(Turno.objects.filter(pk=self.turnos[1].pk).exists())
        evento = EventoAuditoria.objects.get(operacion="baja_turno")
        self.assertEqual(evento.entidad_id, self.turnos[1].pk)
        self.assertEqual(evento.antes["aula"], self.turnos[1].aula)
        listado = self.client.get(reverse("SCT:docente_turnos"))
        self.assertContains(listado, "eliminado del cronograma")

    def test_no_elimina_turno_con_asignacion_docente_rotativa(self):
        comision_vacia = Comision.objects.create(cursada=self.cursada, numero=98)
        TurnoComision.objects.create(
            turno=self.turnos[1], comision=comision_vacia,
            tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
        )
        AsignacionDocente.objects.create(
            docente=self.docente.perfilusuario, comision=comision_vacia,
            unidad=self.actividad.unidad, turno=self.turnos[1], modalidad="rotativa",
        )

        with self.assertRaisesMessage(ValidationError, "asignaciones docentes rotativas"):
            eliminar_turno(self.admin, self.turnos[1].pk)

        self.assertTrue(Turno.objects.filter(pk=self.turnos[1].pk).exists())
        self.assertFalse(EventoAuditoria.objects.exists())

    def test_no_quita_comision_asignada_a_docente_rotativo(self):
        comision_nueva = Comision.objects.create(cursada=self.cursada, numero=98)
        AsignacionDocente.objects.create(
            docente=self.docente.perfilusuario, comision=self.comision,
            unidad=self.actividad.unidad, turno=self.turnos[1], modalidad="rotativa",
        )
        form = formulario("turnos")(
            self.datos_turno(comisiones=[comision_nueva.pk]),
            instance=Turno.objects.get(pk=self.turnos[1].pk), user=self.admin,
        )

        with self.assertRaisesMessage(ValidationError, "comisión asignada a un docente rotativo"):
            guardar(self.admin, "turnos", form)

        self.assertFalse(EventoAuditoria.objects.exists())

    def test_edicion_y_baja_respetan_permisos_y_alcance_de_catedra(self):
        turno = self.turnos[1]
        editar = reverse(
            "SCT:materia_recurso_editar",
            args=[self.cursada.catedra.pk, "turnos", turno.pk],
        )
        eliminar = reverse(
            "SCT:materia_turno_eliminar",
            args=[self.cursada.catedra.pk, turno.pk],
        )

        self.client.force_login(self.alumno.usuario)
        self.assertEqual(self.client.get(editar).status_code, 302)
        self.assertEqual(self.client.post(eliminar).status_code, 302)

        docente_ajeno = self.cuenta("docente_ajeno", "docente")
        self.client.force_login(docente_ajeno)
        self.assertEqual(self.client.get(editar).status_code, 404)
        self.assertEqual(self.client.get(eliminar).status_code, 404)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(editar).status_code, 200)
        self.assertEqual(self.client.get(eliminar).status_code, 200)

    def test_bloquea_edicion_y_baja_de_turno_pasado_o_actividad_cancelada(self):
        turno = self.turnos[1]
        turno.inicio = timezone.now() - timedelta(hours=2)
        turno.fin = timezone.now() - timedelta(hours=1)
        turno.save(update_fields=["inicio", "fin"])
        self.assertIn("ya comenzó o finalizó", motivo_no_editar_turno(turno))
        self.assertIn("ya comenzó o finalizó", motivo_no_eliminar_turno(turno))

        turno.inicio = timezone.now() + timedelta(days=2)
        turno.fin = turno.inicio + timedelta(hours=2)
        turno.save(update_fields=["inicio", "fin"])
        self.actividad.estado = "cancelado"
        self.actividad.save(update_fields=["estado"])
        self.assertIn("actividad está cancelada", motivo_no_editar_turno(turno))
        self.assertIn("actividad está cancelada", motivo_no_eliminar_turno(turno))

    def test_turno_pasado_se_muestra_como_finalizado_sin_cambiar_estado_guardado(self):
        turno = self.turnos[1]
        turno.inicio = timezone.now() - timedelta(minutes=1)
        turno.fin = timezone.now() + timedelta(hours=1)
        turno.save(update_fields=["inicio", "fin"])

        turno.refresh_from_db()
        self.assertEqual(turno.estado, "habilitado")
        self.assertEqual(turno.estado_visible, "finalizado")
        self.assertEqual(turno.estado_visible_etiqueta, "Finalizado")

    def test_regulares_pendientes_de_activar_tambien_ocupan_cupo(self):
        self.alumno.usuario.is_active = False
        self.alumno.usuario.save()
        self.assertEqual(cupos(self.turnos[0])[0], 9)

    def test_ingreso_real_en_raiz_y_cierre_requiere_sesion(self):
        self.assertEqual(self.client.get("/ingresar/").status_code, 404)
        self.assertRedirects(self.client.get("/salir/"), reverse("SCT:inicio") + "?next=/salir/")

    @override_settings(DEBUG=False)
    def test_cronograma_requiere_sesion_fuera_de_demo(self):
        self.assertRedirects(
            self.client.get(reverse("SCT:cronograma")),
            reverse("SCT:inicio") + "?next=/cronograma/",
        )

    def test_registro_incompleto_no_se_persiste(self):
        form = formulario("actividades")({
            "nombre": "", "unidad": self.actividad.unidad_id, "tipo": self.actividad.tipo_id,
        }, user=self.admin)
        with self.assertRaises(ValidationError):
            guardar(self.admin, "actividades", form)
        self.assertEqual(Actividad.objects.count(), 1)
        self.assertFalse(EventoAuditoria.objects.exists())

    @override_settings(DEBUG=True, SCT_ACCESO_DEMO=False)
    def test_demo_distingue_comision_propia_y_turnos_alternativos(self):
        call_command("cargar_demo_academico", stdout=StringIO())
        self.assertRedirects(
            self.client.get(reverse("SCT:cronograma"), {"comision": "2"}),
            reverse("SCT:inicio") + "?next=/cronograma/",
        )

    @override_settings(DEBUG=True, SCT_ACCESO_DEMO=False)
    def test_filtrar_destino_conserva_habitual_y_recuperaciones_autorizadas(self):
        call_command("cargar_demo_academico", stdout=StringIO())
        self.assertRedirects(
            self.client.get(reverse("SCT:cronograma"), {"destino": "6"}),
            reverse("SCT:inicio") + "?next=/cronograma/",
        )

    @override_settings(DEBUG=True)
    def test_demo_es_repetible_y_los_perfiles_no_pueden_autenticarse(self):
        salida = StringIO()
        call_command("cargar_demo_academico", stdout=salida)
        cantidad = Turno.objects.count()
        call_command("cargar_demo_academico", stdout=salida)
        self.assertEqual(Turno.objects.count(), cantidad)
        alumno = get_user_model().objects.get(username="alumno_demo")
        self.assertFalse(alumno.is_active)
        self.assertFalse(alumno.has_usable_password())
