"""Consulta de solo lectura del registro de auditoría (RF27)."""
import json

from django import forms
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.http import require_safe

from SCT.models import EventoAuditoria, PerfilUsuario
from SCT.views.usuarios import restringida

ACCIONES = {
    'RF01': 'Importación de padrón',
    'RF01_fila': 'Actualización de alumno desde padrón',
    'RF02': 'Configuración de cátedra',
    'crear_catedra': 'Alta de cátedra',
    'editar_catedra': 'Edición de cátedra',
    'eliminar_catedra': 'Baja de cátedra',
    'desactivar_cursada': 'Desactivación de cursada',
    'RF03': 'Activación de cuenta',
    'RF03_solicitud': 'Solicitud de registro de alumno',
    'reenvio_activacion': 'Reenvío de activación',
    'RF07': 'Recuperación de contraseña',
    'RF08.3': 'Edición de usuario o alumno',
    'RF08.4': 'Desactivación de cuenta',
    'RF08.4_reactivacion': 'Reactivación de cuenta',
    'RF09.1': 'Alta de actividad',
    'RF09.2': 'Baja de actividad',
    'RF09.3': 'Edición de actividad',
    'RF10': 'Suspensión o cancelación de turno',
    'RF10_cancelacion_sct': 'Cancelación de cambio por suspensión de turno',
    'RF12': 'Solicitud de cambio transitorio',
    'RF13': 'Cancelación de cambio por el estudiante',
    'RF19': 'Cancelación de cambio por administración',
    'RF20': 'Cambio transitorio excepcional',
    'RF21': 'Baja de alumno',
    'RF21_cancelacion_sct': 'Cancelación de cambio por baja de alumno',
    'RF22': 'Asignación de docente',
    'RF22_baja': 'Liberación de docente por desactivación de cursada',
    'RF23': 'Turno de recuperación',
    'RF25_configuracion': 'Configuración de alertas',
    'alta_academica': 'Alta académica',
    'edicion_academica': 'Edición académica',
    'baja_actividad': 'Baja de actividad',
    'baja_turno': 'Baja de turno',
    'carga_demo': 'Carga de datos de demostración',
    'carga_datos_prueba': 'Carga de datos de prueba',
}

ENTIDADES = {
    'actividad': 'Actividad',
    'asignaciondocente': 'Asignación docente',
    'cambiotransitorio': 'Cambio transitorio',
    'catedra': 'Cátedra',
    'comision': 'Comisión',
    'configuracionalertas': 'Configuración de alertas',
    'cursada': 'Cursada',
    'inscripcion': 'Inscripción',
    'padron': 'Padrón',
    'perfilusuario': 'Usuario',
    'turno': 'Turno',
    'unidad': 'Unidad',
}


def nombre_entidad(codigo):
    return ENTIDADES.get(codigo, codigo.replace('_', ' ').capitalize())


def nombre_accion(evento):
    if evento.operacion == 'RF08.2':
        if isinstance(evento.despues, dict) and evento.despues.get('rol') == 'alumno':
            return 'Alta de alumno'
        return 'Alta de usuario'
    return ACCIONES.get(evento.operacion, evento.operacion.replace('_', ' ').capitalize())


def _valor_legible(valor):
    """Representación breve de un valor para el detalle."""
    if valor is None:
        return '—'
    if isinstance(valor, bool):
        return 'Sí' if valor else 'No'
    if isinstance(valor, (dict, list)):
        return json.dumps(valor, ensure_ascii=False, default=str)
    return str(valor)


def _cambios(antes, despues):
    """Estados anterior y actual con los campos que difieren entre instantáneas."""
    if antes is not None and not isinstance(antes, dict):
        antes = {'valor': antes}
    if despues is not None and not isinstance(despues, dict):
        despues = {'valor': despues}
    antes = antes or {}
    despues = despues or {}
    vacio = object()
    estado_anterior = []
    estado_actual = []
    for clave in dict.fromkeys([*antes, *despues]):
        if clave == 'id':
            continue
        previo = antes.get(clave, vacio)
        nuevo = despues.get(clave, vacio)
        if previo == nuevo:
            continue
        campo = clave.replace('_', ' ')
        estado_anterior.append({
            'campo': campo,
            'valor': '—' if previo is vacio else _valor_legible(previo),
        })
        estado_actual.append({
            'campo': campo,
            'valor': '—' if nuevo is vacio else _valor_legible(nuevo),
        })
    return estado_anterior, estado_actual


class FiltrosAuditoria(forms.Form):
    desde = forms.DateField(label='Desde', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    hasta = forms.DateField(label='Hasta', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    operacion = forms.ChoiceField(label='Tipo de acción', required=False)
    rol = forms.ChoiceField(label='Rol', required=False)
    entidad = forms.ChoiceField(label='Entidad afectada', required=False)
    actor = forms.CharField(label='Usuario', max_length=150, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        codigos = EventoAuditoria.objects.exclude(operacion='').order_by().values_list('operacion', flat=True).distinct()
        opciones = []
        for codigo in codigos:
            if codigo == 'RF08.2':
                opciones.extend([('alta_usuario', 'Alta de usuario'), ('alta_alumno', 'Alta de alumno')])
            else:
                opciones.append((codigo, ACCIONES.get(codigo, codigo.replace('_', ' ').capitalize())))
        self.fields['operacion'].choices = [('', 'Todas las acciones')] + sorted(opciones, key=lambda item: item[1])
        roles = [(valor, etiqueta) for valor, etiqueta in PerfilUsuario.Rol.choices]
        roles.append(('Sistema', 'Sistema'))
        self.fields['rol'].choices = [('', 'Todos los roles')] + roles
        entidades = EventoAuditoria.objects.exclude(entidad='').order_by().values_list('entidad', flat=True).distinct()
        opciones_entidad = [(codigo, nombre_entidad(codigo)) for codigo in entidades]
        self.fields['entidad'].choices = [('', 'Todas las entidades')] + sorted(opciones_entidad, key=lambda item: item[1])

    def clean(self):
        datos = super().clean()
        if datos.get('desde') and datos.get('hasta') and datos['desde'] > datos['hasta']:
            raise ValidationError('La fecha desde debe ser anterior o igual a la fecha hasta.')
        return datos


@restringida(admin=True)
@require_safe
def registro(request):
    formulario = FiltrosAuditoria(request.GET)
    eventos = EventoAuditoria.objects.select_related('actor', 'catedra').order_by('-fecha', '-pk')
    if formulario.is_valid():
        datos = formulario.cleaned_data
        if datos['desde']:
            eventos = eventos.filter(fecha__date__gte=datos['desde'])
        if datos['hasta']:
            eventos = eventos.filter(fecha__date__lte=datos['hasta'])
        accion = datos['operacion']
        if accion == 'alta_alumno':
            eventos = eventos.filter(operacion='RF08.2', despues__rol='alumno')
        elif accion == 'alta_usuario':
            eventos = eventos.filter(operacion='RF08.2').filter(
                Q(despues__rol__isnull=True) | ~Q(despues__rol='alumno')
            )
        elif accion:
            eventos = eventos.filter(operacion=accion)
        if datos['rol']:
            eventos = eventos.filter(rol_actor=datos['rol'])
        if datos['entidad']:
            eventos = eventos.filter(entidad=datos['entidad'])
        if datos['actor']:
            texto = datos['actor']
            filtro = Q(actor__username__icontains=texto) | Q(actor__email__icontains=texto) | Q(actor__first_name__icontains=texto) | Q(actor__last_name__icontains=texto)
            if 'sistema'.startswith(texto.casefold()):
                filtro |= Q(actor__isnull=True)
            eventos = eventos.filter(filtro)
    else:
        eventos = eventos.none()
    pagina = Paginator(eventos, 12).get_page(request.GET.get('pagina'))
    for evento in pagina:
        evento.accion_descriptiva = nombre_accion(evento)
        evento.entidad_descriptiva = nombre_entidad(evento.entidad)
        evento.cambios_antes, evento.cambios_actual = _cambios(evento.antes, evento.despues)
    consulta = request.GET.copy()
    consulta.pop('pagina', None)
    return render(request, 'auditoria/registro.html', {'formulario': formulario, 'pagina': pagina, 'consulta': consulta.urlencode()})
