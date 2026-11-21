"""Primer administrador: cuenta inactiva y enlace de activación por correo."""
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction
from django.conf import settings

from SCT.models import PerfilUsuario
from SCT.services.autenticacion import emitir_token
from SCT.services.usuarios import crear_perfil, registrar


class Command(BaseCommand):
    help = "Crea el primer administrador SCT y envía un enlace para definir su contraseña."

    def add_arguments(self, parser):
        parser.add_argument('--correo', required=True)
        parser.add_argument('--nombre', required=True)
        parser.add_argument('--apellido', required=True)
        parser.add_argument('--url', default='http://127.0.0.1:8000')

    def handle(self, *args, **options):
        try:
            with transaction.atomic():
                existentes = PerfilUsuario.objects.select_for_update().filter(rol='administrador', desactivado_en__isnull=True)
                p = existentes.select_related('usuario').filter(correo__iexact=options['correo']).first()
                if existentes.exclude(pk=p.pk if p else None).exists() or (p and (p.usuario.is_active or p.email_confirmado_en)):
                    raise CommandError('Ya existe un administrador SCT. Usá la gestión de usuarios.')
                nueva = p is None
                if nueva:
                    p = crear_perfil(nombre=options['nombre'], apellido=options['apellido'],
                                     correo=options['correo'], rol='administrador')
                emitir_token(p, 'activacion', settings.SCT_URL_PUBLICA or options['url'])
                registrar(None, p, 'RF08.2' if nueva else 'reenvio_activacion', despues={'rol': 'administrador', 'activacion_pendiente': True})
        except ValidationError as exc:
            raise CommandError(' '.join(exc.messages))
        self.stdout.write(self.style.SUCCESS('Administrador creado. Revisá el enlace de activación en el correo (consola en desarrollo).'))
