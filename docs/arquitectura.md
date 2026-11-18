# Arquitectura actual

`config/` contiene configuración y rutas generales. La app existente `SCT/`
contiene el código de dominio. Sus modelos se agrupan en usuarios, académico,
cambios y auditoría. Django usa SQLite local con Docker como entorno del equipo.
