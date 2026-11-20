# Arquitectura actual

`config/` contiene configuración y rutas generales. La app existente `SCT/`
contiene el código de dominio. Sus modelos se agrupan en usuarios, académico,
cambios y auditoría. Django usa SQLite local con Docker como entorno del equipo.

El módulo 2 usa `SCT/forms/academico.py` para formularios y
`SCT/services/academico.py` para alcance de permisos, escrituras auditadas,
validaciones y consulta de cupos. `SCT/views/academico.py` conecta las rutas
de `SCT/urls.py` con sus plantillas. La vista del alumno y sus componentes
están en `SCT/templates/cronograma/`. Los formularios y la confirmación de
baja están en `SCT/templates/listaMaterias/`. El layout académico y el
listado general de gestión siguen en `SCT/templates/SCT/academico/`.
El CSS está en `SCT/static/SCT/css/academico.css`.

La ruta inicial abre el cronograma. Con una sesión iniciada, el módulo usa
el perfil de SCT que provea el módulo 1. En desarrollo hay una vista de
lectura con inscripciones ficticias para probar las recuperaciones por
comisión. La creación de solicitudes corresponde al módulo 3.
