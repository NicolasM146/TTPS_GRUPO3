from django.urls import path

from SCT.views import academico

app_name = 'SCT'

urlpatterns = [
    path('', academico.cronograma, name='inicio'),
    path('cronograma/', academico.cronograma, name='cronograma'),
    path('academico/actividad/<int:pk>/baja/', academico.baja, name='baja'),
    path('academico/<str:recurso>/', academico.listado, name='listado'),
    path('academico/<str:recurso>/crear/', academico.editar, name='crear'),
    path('academico/<str:recurso>/<int:pk>/', academico.editar, name='editar'),
]
