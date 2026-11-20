from django.urls import path

from SCT.views import acceso_demo, academico

app_name = 'SCT'

urlpatterns = [
    path('', academico.cronograma, name='inicio'),
    path('cronograma/', academico.cronograma, name='cronograma'),
    path('demo/ingresar/', acceso_demo.ingresar, name='ingresar_demo'),
    path('demo/salir/', acceso_demo.salir, name='salir_demo'),
]
