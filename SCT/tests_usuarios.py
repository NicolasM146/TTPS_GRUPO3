"""Casos de acceso, privacidad, importación, permisos y bajas del módulo 1."""
import hashlib
import re
import smtplib
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import SESSION_KEY, get_user_model
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from SCT.forms.usuarios import ImportacionForm
from SCT.models import (
    Actividad, CambioTransitorio, Catedra, Comision, Cursada, EventoAuditoria,
    Inscripcion, MembresiaDocente, PerfilUsuario, TipoActividad, TokenConfirmacion, Turno, Unidad,
)
from SCT.services import autenticacion as auth, padron as pad, usuarios as cuentas
from SCT.services.academico import catedras_visibles, cupos

CLAVE = 'Cursada-Segura-2026!'
NUEVA = 'Nueva-Cursada-Segura-2027!'


@override_settings(SCT_LIMITE_INTENTOS=100, SCT_ACCESO_DEMO=False,
                   AUTHENTICATION_BACKENDS=['SCT.services.autenticacion.AccesoSCTBackend'])
class UsuariosTests(TestCase):
    def test_acceso_solo_con_legajo_o_correo_y_clave_minima(self):
        from django.contrib.auth.password_validation import validate_password
        self.activar()
        backend = auth.AccesoSCTBackend()
        self.assertEqual(backend.authenticate(None, username='10001/1', password=CLAVE), self.alumno)
        self.assertEqual(backend.authenticate(None, username=self.alumno.perfilusuario.correo, password=CLAVE), self.alumno)
        self.assertIsNone(backend.authenticate(None, username='admin', password=CLAVE))
        self.assertEqual(backend.authenticate(None, username='admin@example.com', password=CLAVE), self.admin)
        with self.assertRaises(ValidationError):
            validate_password('12345')
        validate_password('123456')
        validate_password('password')

    def test_alta_separada_de_alumnos_y_personal(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:crear_usuario'))
        self.assertNotIn('alumno', [valor for valor, _ in respuesta.context['formulario'].fields['rol'].choices])
        datos = {'nombre': 'Sol', 'apellido': 'Prueba', 'correo': 'sol@example.com',
                 'legajo': '28888/6', 'rol': 'administrador', 'comisiones': [self.comision.pk]}
        respuesta = self.client.post(reverse('SCT:crear_alumno'), datos)
        self.assertRedirects(respuesta, reverse('SCT:padron'))
        perfil_creado = PerfilUsuario.objects.get(legajo='28888/6')
        self.assertEqual(perfil_creado.rol, 'alumno')
        self.assertTrue(Inscripcion.objects.filter(alumno=perfil_creado, comision=self.comision).exists())
        self.client.force_login(self.docente)
        self.assertEqual(self.client.get(reverse('SCT:crear_alumno')).status_code, 200)

    def test_docente_crea_alumno_solo_en_sus_catedras(self):
        self.client.force_login(self.docente)
        datos = {'nombre': 'Juan', 'apellido': 'Docente', 'correo': 'juan.docente@example.com',
                 'legajo': '28001/6', 'rol': 'alumno', 'comisiones': [self.comision.pk]}
        respuesta = self.client.post(reverse('SCT:crear_alumno'), datos)
        self.assertRedirects(respuesta, reverse('SCT:padron'))
        creado = PerfilUsuario.objects.get(legajo='28001/6')
        self.assertEqual(creado.rol, 'alumno')
        self.assertTrue(Inscripcion.objects.filter(alumno=creado, comision=self.comision).exists())
        datos_ajenos = {'nombre': 'Marta', 'apellido': 'Ajena', 'correo': 'marta.ajena@example.com',
                        'legajo': '28002/6', 'rol': 'alumno', 'comisiones': [self.comision_otra.pk]}
        respuesta = self.client.post(reverse('SCT:crear_alumno'), datos_ajenos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(PerfilUsuario.objects.filter(legajo='28002/6').exists())
        self.assertTrue(respuesta.context['formulario'].errors)

    def test_docente_no_puede_editar_ni_crear_personal(self):
        self.client.force_login(self.docente)
        self.assertEqual(self.client.get(reverse('SCT:editar_usuario', args=[self.alumno.perfilusuario.pk])).status_code, 302)
        self.assertEqual(self.client.get(reverse('SCT:crear_usuario')).status_code, 302)

    def test_tono_de_confirmacion_se_define_por_accion_en_formulario_react(self):
        self.client.force_login(self.admin)
        crear = self.client.get(reverse('SCT:crear_usuario'))
        self.assertContains(crear, 'data-confirmacion-tono="primario"')
        self.assertContains(crear, '"peligro": false')

        desactivar = self.client.get(
            reverse('SCT:desactivar_usuario', args=[self.alumno.perfilusuario.pk]),
        )
        self.assertContains(desactivar, 'data-confirmacion-tono="peligro"')
        self.assertContains(desactivar, '"peligro": true')

    def test_filtro_padron_por_catedras_y_permiso_docente(self):
        Inscripcion.objects.create(
            alumno=self.alumno.perfilusuario, cursada=self.cursada2, comision=self.comision_otra,
        )
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:padron'), {'catedras': [self.catedra.pk]})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        respuesta = self.client.get(reverse('SCT:padron'), {'catedras': [self.catedra.pk, self.otra.pk]})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 2)
        self.client.force_login(self.docente)
        respuesta = self.client.get(reverse('SCT:padron'), {'catedras': [self.otra.pk]})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 0)
        self.assertTrue(respuesta.context['formulario'].errors)
        self.assertNotContains(respuesta, self.otra.nombre)

    def test_padron_no_muestra_catedra_dada_de_baja(self):
        Inscripcion.objects.create(alumno=self.alumno.perfilusuario, cursada=self.cursada2,
                                   comision=self.comision_otra)
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:padron'), {'buscar': '10001/1'})
        fila = respuesta.context['pagina'].object_list[0]
        self.assertEqual(fila['catedras'], {'Fisiología', 'Histología'})
        cuentas.baja_inscripcion(self.admin, self.inscripcion.pk, 'Baja de cátedra')
        respuesta = self.client.get(reverse('SCT:padron'), {'buscar': '10001/1'})
        fila = respuesta.context['pagina'].object_list[0]
        self.assertEqual(fila['catedras'], {'Histología'})
        self.assertNotContains(respuesta, 'etiqueta-catedra-padron">Fisiología')
        self.assertContains(respuesta, 'etiqueta-catedra-padron">Histología')

    def test_busqueda_unificada_padron_con_fecha_y_alcance(self):
        self.client.force_login(self.docente)
        for texto in ('Ana Pérez', '10001/1', '10001-1@example.com'):
            with self.subTest(busqueda=texto):
                respuesta = self.client.get(reverse('SCT:padron'), {
                    'buscar': texto, 'desde': timezone.localdate().isoformat(),
                })
                self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        respuesta = self.client.get(reverse('SCT:padron'), {'buscar': 'sin-coincidencias'})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 0)

    def test_busqueda_de_usuarios_por_nombre_apellido_legajo_y_correo(self):
        self.client.force_login(self.admin)
        for texto in ('Ana', 'Pérez', 'Ana Pérez', '10001/1', '10001-1@example.com'):
            with self.subTest(busqueda=texto):
                respuesta = self.client.get(reverse('SCT:usuarios'), {'buscar': texto})
                self.assertContains(respuesta, '10001/1')
                self.assertEqual(respuesta.context['pagina'].paginator.count, 1 if texto in ('10001/1', '10001-1@example.com') else 3)
        respuesta = self.client.get(reverse('SCT:usuarios'), {'buscar': 'sin-coincidencias'})
        self.assertEqual(respuesta.context['pagina'].paginator.count, 0)

    def test_navegacion_principal_respeta_el_rol(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:padron'))
        self.assertContains(respuesta, 'aria-label="Secciones del sistema"')
        self.assertContains(respuesta, 'href="%s"' % reverse('SCT:usuarios'))
        self.assertContains(respuesta, '<a class=\"menu-cuenta__item\" href=\"%s\" aria-current=\"page\">Padrón</a>' % reverse('SCT:padron'), html=True)

        self.client.force_login(self.docente)
        respuesta = self.client.get(reverse('SCT:padron'))
        self.assertContains(respuesta, 'href="%s"' % reverse('SCT:importar_padron'))
        self.assertNotContains(respuesta, 'href="%s"' % reverse('SCT:usuarios'))

        self.alumno.is_active = True
        self.alumno.save(update_fields=['is_active'])
        self.client.force_login(self.alumno)
        respuesta = self.client.get(reverse('SCT:cronograma'))
        self.assertContains(respuesta, '<a href="%s" aria-current="page">Mi cronograma</a>' % reverse('SCT:cronograma'), html=True)
        self.assertNotContains(respuesta, 'href="%s"' % reverse('SCT:padron'))

    @classmethod
    def setUpTestData(cls):
        cls.catedra = Catedra.objects.create(nombre='Fisiología', codigo='FFB')
        cls.otra = Catedra.objects.create(nombre='Histología', codigo='HIS')
        cls.cursada = Cursada.objects.create(catedra=cls.catedra, periodo='2026')
        cls.cursada2 = Cursada.objects.create(catedra=cls.otra, periodo='2026')
        cls.comision = Comision.objects.create(cursada=cls.cursada, numero=1)
        cls.comision2 = Comision.objects.create(cursada=cls.cursada, numero=2)
        cls.comision_otra = Comision.objects.create(cursada=cls.cursada2, numero=1)
        cls.admin = cls.crear('admin', 'administrador')
        cls.docente = cls.crear('docente', 'docente')
        MembresiaDocente.objects.create(docente=cls.docente.perfilusuario, catedra=cls.catedra)
        cls.alumno = cls.crear('10001/1', 'alumno', activa=False)
        cls.inscripcion = Inscripcion.objects.create(alumno=cls.alumno.perfilusuario, cursada=cls.cursada, comision=cls.comision)

    @staticmethod
    def crear(identificador, rol, activa=True):
        u = get_user_model().objects.create_user(identificador, password=CLAVE, first_name='Ana', last_name='Pérez', is_active=activa)
        PerfilUsuario.objects.create(usuario=u, rol=rol, legajo=identificador if rol == 'alumno' else None,
                                    correo=identificador.replace('/', '-') + '@example.com',
                                    email_confirmado_en=timezone.now() if activa else None)
        return u

    def csv(self, texto, nombre='padron.csv'):
        return SimpleUploadedFile(nombre, texto.encode('utf-8'), content_type='text/csv')

    def importar(self, filas, actor=None, cursada=None):
        return pad.importar_padron(actor or self.admin, (cursada or self.cursada).pk,
                                  self.csv('legajo,apellido,nombre,email,comision\n' + filas))

    def token(self, finalidad='activacion', p=None):
        p = p or self.alumno.perfilusuario
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                auth.emitir_token(p, finalidad, 'http://testserver')
        return re.search(r'/enlace/([^/]+)/', mail.outbox[-1].body).group(1)

    def activar(self):
        with self.captureOnCommitCallbacks(execute=True):
            auth.solicitar_registro('10001/1', CLAVE, 'http://testserver')
        secreto = re.search(r'/enlace/([^/]+)/', mail.outbox[-1].body).group(1)
        auth.consumir_token(secreto)
        self.alumno.refresh_from_db()
        return secreto

    def test_registro_envia_al_correo_del_padron_y_activa_una_sola_vez(self):
        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.client.post(reverse('SCT:registro'), {'legajo': '10001/1', 'password': CLAVE, 'confirmacion': CLAVE, 'email': 'atacante@example.com'})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(mail.outbox[-1].to, [self.alumno.perfilusuario.correo])
        secreto = re.search(r'/enlace/([^/]+)/', mail.outbox[-1].body).group(1)
        t = TokenConfirmacion.objects.get()
        self.assertEqual(t.resumen, hashlib.sha256(secreto.encode()).hexdigest())
        self.assertNotIn(secreto, t.resumen)
        self.assertEqual(self.client.get(reverse('SCT:confirmar_enlace', args=[secreto])).status_code, 200)
        self.alumno.refresh_from_db()
        self.assertFalse(self.alumno.is_active)  # GET no consume el enlace.
        self.assertEqual(self.client.post(reverse('SCT:confirmar_enlace', args=[secreto])).status_code, 302)
        self.assertEqual(self.client.post(reverse('SCT:confirmar_enlace', args=[secreto])).status_code, 400)
        self.alumno.refresh_from_db()
        self.assertTrue(self.alumno.is_active)
        self.assertTrue(EventoAuditoria.objects.filter(operacion='RF03').exists())

    def test_registro_inexistente_muestra_error_y_activado_conserva_respuesta_generica(self):
        self.activar()
        mail.outbox.clear()
        r = self.client.post(reverse('SCT:registro'), {'legajo': 'inexistente', 'password': CLAVE, 'confirmacion': CLAVE})
        self.assertFormError(r.context['formulario'], 'legajo', 'El legajo no figura en el padrón.')
        r = self.client.post(reverse('SCT:registro'), {'legajo': '10001/1', 'password': CLAVE, 'confirmacion': CLAVE}, follow=True)
        self.assertContains(r, 'Si los datos corresponden')
        self.assertEqual(len(mail.outbox), 0)

    def test_tokens_expirados_invalidado_y_correo_modificado(self):
        secreto = self.token()
        TokenConfirmacion.objects.update(vence_en=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(ValidationError):
            auth.consumir_token(secreto)
        anterior = self.token()
        vigente = self.token()
        with self.assertRaises(ValidationError):
            auth.consumir_token(anterior)
        PerfilUsuario.objects.filter(pk=self.alumno.perfilusuario.pk).update(correo='otro@example.com')
        with self.assertRaises(ValidationError):
            auth.consumir_token(vigente)

    def test_login_tres_roles_y_errores_genericos(self):
        self.activar()
        for u, identificador, destino in [(self.alumno, '10001/1', 'SCT:cronograma'), (self.docente, 'docente@example.com', 'SCT:docente_turnos'), (self.admin, 'admin@example.com', 'SCT:usuarios')]:
            r = self.client.post(reverse('SCT:inicio'), {'identificador': identificador, 'password': CLAVE})
            self.assertRedirects(r, reverse(destino))
            self.assertIn(SESSION_KEY, self.client.session)
            self.client.post(reverse('SCT:salir'))
            self.assertNotIn(SESSION_KEY, self.client.session)
        errores = [self.client.post(reverse('SCT:inicio'), {'identificador': i, 'password': 'incorrecta'}).content for i in ['admin', 'inexistente']]
        # El texto de error coincide aunque el formulario conserve el identificador ingresado.
        for contenido in errores:
            self.assertIn('No se pudo iniciar sesión'.encode(), contenido)

    def test_recuperacion_anonima_y_cambio_de_clave_invalida_sesiones(self):
        self.activar()
        self.client.post(reverse('SCT:inicio'), {'identificador': '10001/1', 'password': CLAVE})
        with self.captureOnCommitCallbacks(execute=True):
            Client().post(reverse('SCT:recuperar'), {'identificador': self.alumno.perfilusuario.correo})
        secreto = re.search(r'/enlace/([^/]+)/', mail.outbox[-1].body).group(1)
        r = Client().post(reverse('SCT:confirmar_enlace', args=[secreto]), {'password': NUEVA, 'confirmacion': NUEVA})
        self.assertEqual(r.status_code, 302)
        self.alumno.refresh_from_db()
        self.assertTrue(self.alumno.check_password(NUEVA))
        self.client.get(reverse('SCT:inicio'))
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertIsNone(auth.AccesoSCTBackend().authenticate(None, username='10001/1', password=CLAVE))

    def test_cambio_exige_clave_actual_y_confirmacion(self):
        self.activar()
        self.client.force_login(self.alumno)
        url = reverse('SCT:cambiar_password')
        r = self.client.post(url, {'old_password': 'incorrecta', 'new_password1': NUEVA, 'new_password2': NUEVA})
        self.assertEqual(r.status_code, 200)
        r_corta = self.client.post(url, {'old_password': CLAVE, 'new_password1': '12345', 'new_password2': '12345'})
        self.assertEqual(r_corta.status_code, 200)
        r_distinta = self.client.post(url, {'old_password': CLAVE, 'new_password1': NUEVA, 'new_password2': 'OtraClave99!'})
        self.assertEqual(r_distinta.status_code, 200)
        self.assertRedirects(self.client.post(url, {'old_password': CLAVE, 'new_password1': '123456', 'new_password2': '123456'}), reverse('SCT:cronograma'))
        self.alumno.refresh_from_db()
        self.assertTrue(self.alumno.check_password('123456'))
        self.assertIn(SESSION_KEY, self.client.session)

    def test_enlace_cambiar_clave_visible_para_todos_los_roles(self):
        self.activar()
        url_cambio = reverse('SCT:cambiar_password')
        for usuario, vista in [
            (self.alumno, 'SCT:cronograma'),
            (self.docente, 'SCT:docente_turnos'),
            (self.admin, 'SCT:usuarios'),
        ]:
            self.client.force_login(usuario)
            respuesta = self.client.get(reverse(vista))
            self.assertEqual(respuesta.status_code, 200)
            self.assertContains(respuesta, f'href="{url_cambio}"')

    @override_settings(SCT_LIMITE_INTENTOS=2)
    def test_limites_y_ventana(self):
        self.assertTrue(auth.permitir_intento('login', 'admin'))
        self.assertTrue(auth.permitir_intento('login', 'admin'))
        self.assertFalse(auth.permitir_intento('login', 'admin'))
        with patch('SCT.services.autenticacion.timezone.now', return_value=timezone.now() + timedelta(minutes=16)):
            self.assertTrue(auth.permitir_intento('login', 'admin'))
        from SCT.models import LimiteIntentos
        self.assertNotIn('admin', LimiteIntentos.objects.first().clave)

    def test_csv_idempotente_y_nueva_catedra_sin_duplicar_alumno(self):
        primero = self.importar('20001/1,Gómez,José,jose@example.com,1\n')
        segundo = self.importar('20001/1,Gómez,José,jose@example.com,1\n')
        tercero = self.importar('20001/1,Gómez,José,jose@example.com,1\n', cursada=self.cursada2)
        self.assertEqual(primero['creados'], 1)
        self.assertEqual(segundo['sin_cambios'], 1)
        self.assertEqual(tercero['actualizados'], 1)
        p = PerfilUsuario.objects.get(legajo='20001/1')
        self.assertEqual(p.inscripcion_set.count(), 2)
        self.assertEqual(PerfilUsuario.objects.filter(legajo='20001/1').count(), 1)
        self.assertFalse(p.usuario.is_active)
        self.assertFalse(p.usuario.has_usable_password())

    def test_csv_conflictos_revierten_fila_y_acepta_validas(self):
        self.activar()
        resultado = self.importar('10001/1,Alterado,Alterado,cambio@example.com,1\n20001/1,Gómez,José,jose@example.com,1\n20001/1,Gómez,José,jose@example.com,1\n10001/1,Pérez,Ana,10001-1@example.com,2\n')
        self.assertEqual(resultado['creados'], 1)
        self.assertEqual(len(resultado['errores']), 3)
        self.alumno.refresh_from_db()
        self.assertEqual(self.alumno.last_name, 'Pérez')
        self.assertEqual(self.inscripcion.comision_id, self.comision.pk)
        resultado = self.importar('10001/1,Otro,Nombre,10001-1@example.com,2\n')
        self.assertEqual(len(resultado['errores']), 1)
        self.alumno.refresh_from_db()
        self.assertEqual(self.alumno.last_name, 'Pérez')

    def test_csv_estructura_encoding_tamano_y_filas_invalidas(self):
        for archivo in [self.csv('legajo,nombre\n1,Ana'), SimpleUploadedFile('x.csv', b'\xff'), self.csv('x', 'x.txt'), self.csv('legajo,nombre,apellido,email,correo,comision\n')]:
            with self.assertRaises(ValidationError):
                pad.importar_padron(self.admin, self.cursada.pk, archivo)
        with override_settings(SCT_CSV_MAX_BYTES=10):
            with self.assertRaises(ValidationError):
                self.importar('20001/1,Gómez,José,jose@example.com,1\n')
        r = self.importar('bad,Pérez,Ana,no-es-correo,1\n30001/1,Pérez,Ana,ana3@example.com,0\n')
        self.assertEqual(len(r['errores']), 2)
        self.assertEqual(r['procesados'], 0)
        self.assertFalse(PerfilUsuario.objects.filter(legajo='bad').exists())
        self.assertFalse(Comision.objects.filter(cursada=self.cursada, numero__lte=0).exists())

    def test_importacion_muestra_primero_la_cursada_creada_mas_recientemente(self):
        Cursada.objects.create(catedra=self.otra, periodo="2099")
        mas_nueva = Cursada.objects.create(catedra=self.catedra, periodo="2025")

        form = ImportacionForm(actor=self.admin)

        self.assertEqual(form.fields["cursada"].queryset.first(), mas_nueva)

    def test_csv_crea_comisiones_faltantes_y_rechaza_no_positivas(self):
        r = self.importar(
            '21001/1,Gómez,José,jose21@example.com,7\n'
            '21002/1,Pérez,Ana,ana21@example.com,7\n'
        )
        self.assertEqual(r['creados'], 2)
        self.assertEqual(r['comisiones_creadas'], 1)
        comision = Comision.objects.get(cursada=self.cursada, numero=7)
        self.assertEqual(
            Inscripcion.objects.filter(comision=comision, fecha_baja__isnull=True).count(), 2,
        )
        self.assertEqual(
            EventoAuditoria.objects.filter(
                operacion='alta_academica', entidad='comision', entidad_id=comision.pk,
            ).count(), 1,
        )
        r = self.importar('21001/1,Gómez,José,jose21@example.com,7\n')
        self.assertEqual(r['comisiones_creadas'], 0)
        self.assertEqual(Comision.objects.filter(cursada=self.cursada, numero=7).count(), 1)

        r = self.importar(
            '21003/1,Álvarez,Luis,luis21@example.com,0\n'
            '21004/1,Sosa,María,maria21@example.com,-1\n'
            '21005/1,Ruiz,Ana,ana22@example.com,ABC\n'
            '21006/1,Díaz,Juan,juan22@example.com,1.5\n'
            '21007/1,Paz,Sol,sol22@example.com,99999999999999999999\n'
            'bad,Error,Fila,no-es-correo,8\n'
        )
        self.assertEqual(len(r['errores']), 6)
        self.assertEqual(r['procesados'], 0)
        self.assertEqual(r['comisiones_creadas'], 0)
        self.assertFalse(Comision.objects.filter(cursada=self.cursada, numero__lte=0).exists())
        self.assertFalse(Comision.objects.filter(cursada=self.cursada, numero=8).exists())
        self.assertFalse(
            PerfilUsuario.objects.filter(legajo__in=['21003/1', '21004/1', '21005/1', '21006/1', '21007/1', 'bad']).exists()
        )

    def test_vista_importar_con_catedra_nueva_crea_cursada_y_comisiones(self):
        self.client.force_login(self.admin)
        r_cat = self.client.post(reverse('SCT:crear_materia'), {
            'nombre': 'Anatomía',
            'codigo': 'ANA-01',
            'anticipacion_minutos': 60,
            'dias_apertura': 7,
            'limite_sct_por_defecto': 4,
        })
        self.assertEqual(r_cat.status_code, 302)
        cursada_nueva = Cursada.objects.get(
            catedra__codigo='ANA-01', periodo=str(timezone.localdate().year),
        )
        archivo = self.csv(
            'legajo,apellido,nombre,correo,comision\n'
            '22001/1,López,Mara,mara22@example.com,12\n'
        )
        r_imp = self.client.post(reverse('SCT:importar_padron'), {
            'cursada': cursada_nueva.pk,
            'archivo': archivo,
        })
        self.assertEqual(r_imp.status_code, 200)
        self.assertContains(r_imp, 'Comisiones creadas: 1')
        comision = Comision.objects.get(cursada=cursada_nueva, numero=12)
        self.assertTrue(
            Inscripcion.objects.filter(
                alumno__legajo='22001/1', cursada=cursada_nueva, comision=comision, fecha_baja__isnull=True,
            ).exists()
        )

    def test_csv_docente_solo_en_catedra_asignada(self):
        self.assertTrue(catedras_visibles(self.docente).filter(pk=self.catedra.pk).exists())
        self.importar('20001/1,Gómez,José,jose@example.com,1\n', actor=self.docente)
        with self.assertRaises(PermissionDenied):
            self.importar('20001/1,Gómez,José,jose@example.com,1\n', actor=self.docente, cursada=self.cursada2)
        with self.assertRaises(PermissionDenied):
            self.importar('20001/1,Gómez,José,jose@example.com,1\n', actor=self.alumno)

    def test_busqueda_y_privacidad_por_catedra(self):
        self.importar('30001/1,Privado,Otra,privado@example.com,1\n', cursada=self.cursada2)
        self.client.force_login(self.docente)
        r = self.client.get(reverse('SCT:padron'))
        self.assertNotContains(r, 'privado@example.com')
        self.assertContains(r, 'Pérez')
        self.assertEqual(pad.consultar_padron(self.docente, {'nombre': 'Ana Pérez', 'legajo': '10001'}).count(), 1)
        self.assertEqual(pad.consultar_padron(self.docente, {'dni': 'inexistente'}).count(), 0)
        self.assertEqual(pad.consultar_padron(self.docente, {'desde': timezone.localdate()}).count(), 1)

    def test_permisos_rutas_y_superusuario_sin_rol(self):
        protegidas = ['SCT:usuarios', 'SCT:crear_usuario']
        for u in [self.docente, self.crear('activo', 'alumno')]:
            self.client.force_login(u)
            for ruta in protegidas:
                self.assertEqual(self.client.get(reverse(ruta)).status_code, 302)
        self.client.force_login(get_user_model().objects.create_superuser('tecnico', 't@example.com', CLAVE))
        self.assertEqual(self.client.get(reverse('SCT:usuarios')).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('SCT:padron')).status_code, 302)

    def test_alta_docente_activacion_y_edicion_auditadas(self):
        self.client.force_login(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse('SCT:crear_usuario'), {'nombre': 'Docente', 'apellido': 'Nuevo', 'correo': 'nuevo@example.com', 'rol': 'docente', 'catedras': [self.catedra.pk]})
        self.assertRedirects(r, reverse('SCT:usuarios'))
        p = PerfilUsuario.objects.get(correo='nuevo@example.com')
        self.assertTrue(MembresiaDocente.objects.filter(docente=p, catedra=self.catedra).exists())
        secreto = re.search(r'/enlace/([^/]+)/', mail.outbox[-1].body).group(1)
        auth.consumir_token(secreto, NUEVA)
        p.refresh_from_db()
        self.assertTrue(p.usuario.is_active)
        datos = {'nombre': 'Editado', 'apellido': 'Nuevo', 'correo': p.correo, 'rol': 'docente', 'catedras': [self.catedra.pk]}
        self.assertEqual(self.client.post(reverse('SCT:editar_usuario', args=[p.pk]), datos).status_code, 302)
        self.assertTrue(EventoAuditoria.objects.filter(operacion='RF08.3').exists())
        eventos = str(list(EventoAuditoria.objects.values()))
        self.assertNotIn(NUEVA, eventos)
        self.assertNotIn(secreto, eventos)
        self.assertNotIn('pbkdf2', eventos)

    @patch(
        'SCT.services.autenticacion.mail.send_mail',
        side_effect=smtplib.SMTPRecipientsRefused({'ficticio@example.com': (550, b'no existe')}),
    )
    def test_alta_con_correo_rechazado_no_devuelve_500_y_conserva_cuenta(self, enviar):
        self.client.force_login(self.admin)
        datos = {
            'nombre': 'Docente', 'apellido': 'Sin correo', 'correo': 'ficticio@example.com',
            'rol': 'docente', 'catedras': [self.catedra.pk],
        }

        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.client.post(reverse('SCT:crear_usuario'), datos)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'La cuenta fue creada, pero no se pudo enviar el correo de activación.')
        self.assertContains(respuesta, 'Activar manualmente')
        enlace = respuesta.context['url_activacion_manual']
        self.assertRegex(enlace, r'/enlace/[^/]+/$')
        self.assertEqual(self.client.get(enlace).status_code, 200)
        self.assertTrue(PerfilUsuario.objects.filter(correo='ficticio@example.com').exists())
        enviar.assert_called_once()

    @patch(
        'SCT.services.autenticacion.mail.send_mail',
        side_effect=OSError('conexión SMTP rechazada'),
    )
    def test_alta_alumno_con_correo_rechazado_ofrece_activacion_manual(self, enviar):
        self.client.force_login(self.docente)
        datos = {
            'nombre': 'Alumno', 'apellido': 'Sin correo', 'correo': 'alumno-ficticio@example.com',
            'rol': 'alumno', 'legajo': '39999/9', 'comisiones': [self.comision.pk],
        }
        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.client.post(reverse('SCT:crear_alumno'), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Activar manualmente')
        enlace = respuesta.context['url_activacion_manual']
        self.assertEqual(self.client.get(enlace).status_code, 200)
        enviar.assert_called_once()

    @patch(
        'SCT.services.autenticacion.mail.send_mail',
        side_effect=OSError('conexión SMTP rechazada'),
    )
    def test_reenvio_con_error_smtp_no_devuelve_500(self, enviar):
        self.client.force_login(self.admin)

        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.client.post(
                reverse('SCT:invitar_usuario', args=[self.alumno.perfilusuario.pk]),
                follow=True,
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'La cuenta fue creada, pero no se pudo enviar el correo de activación.')
        enviar.assert_called_once()

    def test_alta_estudiante_requiere_legajo_comision_y_conserva_identidad(self):
        datos = {'nombre': 'Nuevo', 'apellido': 'Estudiante', 'correo': 'nuevo@example.com', 'rol': 'alumno', 'legajo': '30001/1', 'comisiones': [self.comision, self.comision_otra]}
        p = cuentas.guardar_cuenta(self.admin, datos)
        self.assertEqual(p.inscripcion_set.count(), 2)
        with self.assertRaises(ValidationError):
            cuentas.guardar_cuenta(self.admin, datos)
        self.assertEqual(PerfilUsuario.objects.filter(legajo='30001/1').count(), 1)
        datos['legajo'] = ''
        with self.assertRaises(ValidationError):
            cuentas.guardar_cuenta(self.admin, datos)

    def test_editar_alumno_desmarca_catedra_y_registra_baja_con_motivo(self):
        otra = Inscripcion.objects.create(
            alumno=self.alumno.perfilusuario, cursada=self.cursada2, comision=self.comision_otra,
        )
        self.client.force_login(self.admin)
        url = reverse('SCT:editar_usuario', args=[self.alumno.perfilusuario.pk])
        datos = {
            'nombre': self.alumno.first_name, 'apellido': self.alumno.last_name,
            'correo': self.alumno.perfilusuario.correo, 'rol': 'alumno',
            'legajo': self.alumno.perfilusuario.legajo, 'comisiones': [self.comision_otra.pk],
        }
        respuesta = self.client.post(url, datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Indicá el motivo para registrar la baja')
        self.inscripcion.refresh_from_db()
        self.assertIsNone(self.inscripcion.fecha_baja)

        datos['motivo_baja'] = 'El estudiante dejó de cursar Fisiología.'
        respuesta = self.client.post(url, datos)
        self.assertRedirects(respuesta, reverse('SCT:padron'))
        self.inscripcion.refresh_from_db()
        otra.refresh_from_db()
        self.assertIsNotNone(self.inscripcion.fecha_baja)
        self.assertIsNone(otra.fecha_baja)
        evento = EventoAuditoria.objects.get(operacion='RF21', entidad_id=self.inscripcion.pk)
        self.assertEqual(evento.justificacion, datos['motivo_baja'])

    def test_editar_alumno_permite_cambiar_comision_en_la_misma_catedra(self):
        nueva_comision = Comision.objects.create(cursada=self.cursada, numero=9)
        datos = {
            'nombre': self.alumno.first_name, 'apellido': self.alumno.last_name,
            'correo': self.alumno.perfilusuario.correo, 'rol': 'alumno',
            'legajo': self.alumno.perfilusuario.legajo, 'comisiones': [nueva_comision],
            'motivo_baja': 'Reasignación de comisión.',
        }

        cuentas.guardar_cuenta(self.admin, datos, self.alumno.perfilusuario.pk)

        self.inscripcion.refresh_from_db()
        nueva = Inscripcion.objects.get(alumno=self.alumno.perfilusuario, comision=nueva_comision)
        self.assertIsNotNone(self.inscripcion.fecha_baja)
        self.assertIsNone(nueva.fecha_baja)

    def test_editar_alumno_puede_dar_de_baja_su_ultima_catedra(self):
        datos = {
            'nombre': self.alumno.first_name, 'apellido': self.alumno.last_name,
            'correo': self.alumno.perfilusuario.correo, 'rol': 'alumno',
            'legajo': self.alumno.perfilusuario.legajo, 'comisiones': [],
            'motivo_baja': 'Fin de cursada en la institución.',
        }
        cuentas.guardar_cuenta(self.admin, datos, self.alumno.perfilusuario.pk)
        self.inscripcion.refresh_from_db()
        self.assertIsNotNone(self.inscripcion.fecha_baja)

    def test_baja_catedra_cancela_sct_futuro_y_libera_sin_afectar_otra(self):
        otra = Inscripcion.objects.create(alumno=self.alumno.perfilusuario, cursada=self.cursada2, comision=self.comision_otra)
        unidad = Unidad.objects.create(cursada=self.cursada, numero=1, fecha_inicio=timezone.localdate(), fecha_fin=timezone.localdate()+timedelta(days=14))
        actividad = Actividad.objects.create(unidad=unidad, tipo=TipoActividad.objects.create(nombre='TP'), nombre='TP')
        inicio = timezone.now() + timedelta(days=2)
        origen = Turno.objects.create(actividad=actividad, inicio=inicio, fin=inicio+timedelta(hours=1), capacidad=10)
        destino = Turno.objects.create(actividad=actividad, inicio=inicio, fin=inicio+timedelta(hours=1), capacidad=10)
        cambio = CambioTransitorio.objects.create(inscripcion=self.inscripcion, actividad=actividad, turno_origen=origen, turno_destino=destino)
        cuentas.baja_inscripcion(self.admin, self.inscripcion.pk, 'Baja de cátedra')
        cambio.refresh_from_db()
        self.inscripcion.refresh_from_db()
        otra.refresh_from_db()
        self.assertIsNotNone(self.inscripcion.fecha_baja)
        self.assertIsNone(otra.fecha_baja)
        self.assertEqual(cambio.estado, 'cancelado_admin')
        self.assertEqual(cupos(destino)[0], 10)
        eventos = EventoAuditoria.objects.count()
        cuentas.baja_inscripcion(self.admin, self.inscripcion.pk, 'Repetida')
        self.assertEqual(eventos, EventoAuditoria.objects.count())
        self.assertEqual(CambioTransitorio.objects.count(), 1)

    def test_desactivacion_impide_registro_e_invalida_sesion_y_token(self):
        self.activar()
        self.client.force_login(self.alumno)
        secreto = self.token('recuperacion')
        cuentas.desactivar_cuenta(self.admin, self.alumno.perfilusuario.pk, 'Baja global')
        self.client.get(reverse('SCT:inicio'))
        self.assertNotIn(SESSION_KEY, self.client.session)
        with self.assertRaises(ValidationError):
            auth.consumir_token(secreto, NUEVA)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            auth.solicitar_registro('10001/1', CLAVE, 'http://testserver')
        self.assertEqual(len(mail.outbox), 0)

    def test_desactivar_pendiente_y_proteger_administrador(self):
        cuentas.desactivar_cuenta(self.admin, self.alumno.perfilusuario.pk, 'Baja antes de activar')
        self.alumno.perfilusuario.refresh_from_db()
        self.assertIsNotNone(self.alumno.perfilusuario.desactivado_en)
        with self.assertRaises(ValidationError):
            cuentas.desactivar_cuenta(self.admin, self.admin.perfilusuario.pk, 'Propia cuenta')
        with self.assertRaises(PermissionDenied):
            cuentas.desactivar_cuenta(self.docente, self.admin.perfilusuario.pk, 'Sin permiso')

    def test_eliminacion_logica_solo_admin_conserva_historial_y_no_reactiva(self):
        with self.assertRaises(PermissionDenied):
            cuentas.eliminar_cuenta_logica(self.docente, self.admin.perfilusuario.pk, 'Sin permiso')

        cuentas.eliminar_cuenta_logica(self.admin, self.docente.perfilusuario.pk, 'Fin de vínculo')
        perfil = PerfilUsuario.objects.get(pk=self.docente.perfilusuario.pk)
        self.assertIsNotNone(perfil.eliminado_en)
        self.assertIsNotNone(perfil.desactivado_en)
        self.assertFalse(perfil.usuario.is_active)
        self.assertTrue(EventoAuditoria.objects.filter(
            entidad='perfilusuario', entidad_id=perfil.pk,
            operacion='RF08.4_eliminacion_logica', justificacion='Fin de vínculo',
        ).exists())
        with self.assertRaises(ValidationError):
            cuentas.reactivar_cuenta(self.admin, perfil.pk)

    def test_correo_de_cuenta_eliminada_se_puede_reutilizar(self):
        correo = self.docente.perfilusuario.correo
        cuentas.eliminar_cuenta_logica(self.admin, self.docente.perfilusuario.pk, 'Fin de vínculo')
        nueva = cuentas.guardar_cuenta(self.admin, {
            'nombre': 'Nuevo', 'apellido': 'Docente', 'correo': correo.upper(),
            'rol': PerfilUsuario.Rol.DOCENTE, 'catedras': [self.catedra],
        })
        self.assertNotEqual(nueva.pk, self.docente.perfilusuario.pk)
        self.assertEqual(nueva.correo, correo.upper().lower())

    def test_correo_de_cuenta_eliminada_no_se_usa_para_login_ni_recuperacion(self):
        correo = self.docente.perfilusuario.correo
        cuentas.eliminar_cuenta_logica(self.admin, self.docente.perfilusuario.pk, 'Fin de vínculo')
        self.assertIsNone(auth.identificar(correo))
        self.assertIsNone(auth.solicitar_recuperacion(correo, 'http://testserver'))

    def test_endpoint_eliminacion_logica_requiere_post_y_admin(self):
        url = reverse('SCT:eliminar_usuario', args=[self.docente.perfilusuario.pk])
        self.client.force_login(self.docente)
        self.assertIn(self.client.post(url, {'motivo': 'No autorizado'}).status_code, (302, 403))
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        respuesta = self.client.post(url, {'motivo': 'Baja administrativa'})
        self.assertRedirects(respuesta, reverse('SCT:usuarios'))
        self.assertIsNotNone(PerfilUsuario.objects.get(pk=self.docente.perfilusuario.pk).eliminado_en)

    def test_listado_no_muestra_cuentas_eliminadas(self):
        cuentas.eliminar_cuenta_logica(self.admin, self.docente.perfilusuario.pk, 'Baja administrativa')
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse('SCT:usuarios'))
        self.assertNotContains(respuesta, self.docente.perfilusuario.correo)

    def test_csrf_y_mutaciones_por_post(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.admin)
        for url in [reverse('SCT:salir'), reverse('SCT:invitar_usuario', args=[self.alumno.perfilusuario.pk])]:
            self.assertEqual(c.get(url).status_code, 405)
            self.assertEqual(c.post(url).status_code, 403)
        self.assertEqual(c.post(reverse('SCT:importar_padron')).status_code, 403)

    def test_pantallas_y_filtros_invalidos(self):
        self.client.force_login(self.admin)
        for ruta in ['SCT:usuarios', 'SCT:padron', 'SCT:crear_usuario', 'SCT:importar_padron', 'SCT:cambiar_password']:
            self.assertContains(self.client.get(reverse(ruta)), 'Cerrar sesión')
        r = self.client.get(reverse('SCT:padron'), {'desde': 'fecha-invalida'})
        self.assertContains(r, 'Introduzca una fecha válida')
        self.assertContains(r, '0 resultados')

    def test_bootstrap_no_otorga_privilegios_por_superusuario(self):
        with self.assertRaises(CommandError):
            call_command('crear_admin_sct', correo='primero@example.com', nombre='Primer', apellido='Admin', stdout=StringIO())

    def test_auditoria_inmutable_en_orm_y_base_de_datos(self):
        e = EventoAuditoria.objects.create(operacion='prueba', entidad='usuario')
        e.operacion = 'modificada'
        for accion in [e.save, e.delete, lambda: EventoAuditoria.objects.filter(pk=e.pk).update(operacion='otra'), lambda: EventoAuditoria.objects.filter(pk=e.pk).delete()]:
            with self.assertRaises(PermissionError):
                accion()
        for sql in ["UPDATE \"SCT_eventoauditoria\" SET operacion = 'otra' WHERE id = %s", 'DELETE FROM "SCT_eventoauditoria" WHERE id = %s']:
            with self.assertRaises(IntegrityError):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(sql, [e.pk])
        e.refresh_from_db()
        self.assertEqual(e.operacion, 'prueba')

    def test_bootstrap_crea_admin_inactivo_con_activacion(self):
        PerfilUsuario.objects.filter(pk=self.admin.perfilusuario.pk).update(rol='docente')
        with self.captureOnCommitCallbacks(execute=True):
            call_command('crear_admin_sct', correo='primero@example.com', nombre='Primer', apellido='Admin', stdout=StringIO())
        p = PerfilUsuario.objects.get(correo='primero@example.com')
        with self.captureOnCommitCallbacks(execute=True):
            call_command('crear_admin_sct', correo='primero@example.com', nombre='Primer', apellido='Admin', stdout=StringIO())
        self.assertEqual(PerfilUsuario.objects.filter(correo='primero@example.com').count(), 1)
        self.assertEqual(TokenConfirmacion.objects.filter(perfil=p, invalidado_en__isnull=True).count(), 1)
        self.assertFalse(p.usuario.is_active)
        self.assertFalse(p.usuario.has_usable_password())
        secreto = re.search(r'/enlace/([^/]+)/', mail.outbox[-1].body).group(1)
        auth.consumir_token(secreto, NUEVA)
        p.usuario.refresh_from_db()
        self.assertTrue(p.usuario.is_active)
        self.assertEqual(p.rol, 'administrador')

    def test_csv_semicolon_bom_y_rollback_si_falla_auditoria(self):
        texto = '\ufefflegajo;apellido;nombre;correo;comision;dni\n40001/1;Muñoz;Lucía;lucia@example.com;1;12345678\n'
        r = pad.importar_padron(self.admin, self.cursada.pk, self.csv(texto))
        self.assertEqual(r['creados'], 1)
        self.assertEqual(pad.consultar_padron(self.admin, {'dni': '12345678'}).count(), 1)
        with patch('SCT.services.padron.registrar', side_effect=RuntimeError('Auditoría no disponible')):
            with self.assertRaises(RuntimeError):
                self.importar('50001/1,Apellido,Nombre,nombre5@example.com,1\n')
        self.assertFalse(PerfilUsuario.objects.filter(legajo='50001/1').exists())
