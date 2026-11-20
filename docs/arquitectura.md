# Arquitectura actual

`config/` contiene configuración y rutas generales. La app existente `SCT/`
contiene el código de dominio. Sus modelos se agrupan en usuarios, académico,
cambios y auditoría. Django usa SQLite local con Docker como entorno del equipo.

`SCT/views/academico.py` conecta el cronograma con las plantillas en
`SCT/templates/cronograma/`. El ingreso de prueba usa `SCT/templates/login/`.
Ambos heredan de `SCT/templates/layout.html`, que incluye la barra
institucional y toma de `SCT/templates/base.html` la estructura HTML.
El layout del estudiante carga los estilos y agrega el panel de materias.

Las validaciones de gestión quedan en `SCT/forms/academico.py` y los servicios
de permisos, escritura y auditoría en `SCT/services/academico.py`, disponibles
para conectar a futuras pantallas de gestión. En esta rama se retiraron las
rutas y plantillas de esa interfaz.

La ruta inicial abre el cronograma. Con una sesión iniciada, el módulo usa
el perfil de SCT que provea el módulo 1. En desarrollo hay una vista de
lectura con inscripciones ficticias para probar las recuperaciones por
comisión. La creación de solicitudes corresponde al módulo 3.
