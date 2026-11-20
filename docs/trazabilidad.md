# Trazabilidad del esquema SCT

| RF | Módulo | Estado | Verificación |
| --- | --- | --- | --- |
| 01–08, 17, 21 | Usuarios e inscripciones | Esquema; importación y autenticación pendientes | Legajo e inscripción activa |
| RF02 | Académico | Validación y guardado de políticas con alcance por cátedra y auditoría. Pantalla pendiente | AcademicoTests.test_politica_se_guarda_y_audita |
| RF09.1–RF09.3 | Académico | Servicios de alta/edición y baja lógica de actividad sin SCT vinculados. Pantallas pendientes | Validación de horarios, capacidad, relaciones y baja |
| RF11 | Cronograma | Consulta por inscripción, filtro de comisión de destino, cupos, ventanas y exclusión de recuperaciones ajenas; vista de ejemplo en desarrollo | Visibilidad, filtro de alternativas, ventana, estados y cálculo de cupos |
| RF23 | Académico | Servicio de recuperaciones con comisiones autorizadas y auditoría. Pantalla de alta pendiente | test_recuperacion_restringida_desde_formulario |
| RF10, RF22 | Operaciones docentes | Asignaciones existentes definen alcance; gestión y suspensión pendientes del módulo 4 | Sin implementación nueva de esos flujos |
| 12–14, 18–20 | Cambios | Esquema; motor y cupos pendientes | Origen/destino y unicidad de cambios activos |
| 15–16, 24–25 | Consultas y reportes | Pendientes | — |
| RF26–RF27 | Auditoría | Escritura transaccional para módulo académico; consulta e inmutabilidad integral pendientes del módulo 5 | Actor y cambios de políticas/altas/bajas |
