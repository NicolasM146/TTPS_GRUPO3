from django.urls import path

from SCT.views import (
    acceso_demo, academico, alertas, auditoria, cambios, docentes, estadisticas, movimientos, usuarios,
)

app_name = 'SCT'

urlpatterns = [
    path('', usuarios.ingresar, name='inicio'),
    path('salir/', usuarios.salir, name='salir'),
    path('registro/', usuarios.registro, name='registro'),
    path('recuperar/', usuarios.recuperar, name='recuperar'),
    path('enlace/<str:secreto>/', usuarios.confirmar_enlace, name='confirmar_enlace'),
    path('cambiar-clave/', usuarios.cambiar_password, name='cambiar_password'),
    path('padron/', usuarios.padron, name='padron'),
    path('padron/nuevo/', usuarios.cuenta, {'crear_alumno': True}, name='crear_alumno'),
    path('padron/importar/', usuarios.importar, name='importar_padron'),
    path('padron/<int:pk>/baja/', usuarios.baja, name='baja_inscripcion'),
    path('padron/<int:pk>/movimientos/', movimientos.alumno, name='movimientos_alumno'),
    path('usuarios/', usuarios.usuarios, name='usuarios'),
    path('auditoria/', auditoria.registro, name='auditoria'),
    path('estadisticas/', estadisticas.panel, name='estadisticas'),
    path('alertas/', alertas.panel, name='alertas'),
    path('alertas/configuracion/', alertas.configuracion, name='alertas_configuracion'),
    path('usuarios/nuevo/', usuarios.cuenta, name='crear_usuario'),
    path('usuarios/<int:pk>/editar/', usuarios.cuenta, name='editar_usuario'),
    path('usuarios/<int:pk>/desactivar/', usuarios.desactivar, name='desactivar_usuario'),
    path('usuarios/<int:pk>/reactivar/', usuarios.reactivar, name='reactivar_usuario'),
    path('usuarios/<int:pk>/invitar/', usuarios.reenviar_invitacion, name='invitar_usuario'),
    path('cronograma/', academico.cronograma, name='cronograma'),
    path('demo/ingresar/', acceso_demo.ingresar, name='ingresar_demo'),
    path('demo/salir/', acceso_demo.salir, name='salir_demo'),
    path('docente/turnos/', docentes.turnos, name='docente_turnos'),
    path('docente/turnos/<int:pk>/', docentes.turno_detalle, name='docente_turno'),
    path('docente/turnos/<int:pk>/exportar/', docentes.exportar, name='docente_exportar'),
    path('docente/asignaciones/', docentes.asignaciones, name='asignaciones'),
    path('docente/turnos/<int:pk>/suspender/', docentes.suspender_turno, name='docente_turno_suspender'),
    path('docente/actividades/<int:pk>/suspender/', docentes.suspender_actividad, name='docente_actividad_suspender'),
    path('docente/cambios/', docentes.cambios, name='docente_cambios'),
    path('docente/cambios/excepcional/', docentes.cambio_excepcional, name='docente_excepcional'),
    path('docente/cambios/<int:pk>/cancelar/', docentes.cancelar_cambio, name='docente_cambio_cancelar'),
    path('cambios/solicitar/', cambios.solicitar, name='solicitar_cambio'),
    path('mis-cambios/', cambios.mis_cambios, name='mis_cambios'),
    path('mis-cambios/<int:pk>/', cambios.comprobante, name='comprobante_cambio'),
    path('mis-cambios/<int:pk>/cancelar/', cambios.cancelar, name='cancelar_mi_cambio'),
]
