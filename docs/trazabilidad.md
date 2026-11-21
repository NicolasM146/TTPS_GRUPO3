# Trazabilidad del esquema SCT

| RF | Módulo | Estado | Verificación |
| --- | --- | --- | --- |
| RF01 | Padrón | Importación CSV provisional, identidad por legajo, inscripciones e informe por fila | UsuariosTests: CSV válido, repetido, otra cátedra, conflictos, permisos y rollback |
| RF03 | Acceso | Registro desde padrón, envío al correo registrado y activación | UsuariosTests: registro, desconocido/activado, token vencido/usado, cuenta de baja |
| RF04–RF07 | Acceso | Login/logout, cambio y recuperación de contraseña; límites persistentes | UsuariosTests: tres roles, CSRF, contraseña actual, recuperación y sesiones |
| RF08.1–RF08.4 | Usuarios | Listado, alta con invitación, edición segura y desactivación lógica | UsuariosTests: alta, edición, permisos, auditoría, autodesactivación y bootstrap |
| RF17 | Padrón | Filtros por legajo, DNI, nombre y fecha de inscripción con alcance docente | UsuariosTests: búsqueda y privacidad entre cátedras |
| RF21 | Inscripciones | Baja individual o global, plazas derivadas y cancelación de SCT futuros | UsuariosTests: baja con SCT, otra cátedra vigente, idempotencia e historial |
| RF02 | Académico | Validación y guardado de políticas con alcance por cátedra y auditoría. Pantalla pendiente | AcademicoTests.test_politica_se_guarda_y_audita |
| RF09.1–RF09.3 | Académico | Servicios de alta/edición y baja lógica de actividad sin SCT vinculados. Pantallas pendientes | Validación de horarios, capacidad, relaciones y baja |
| RF11 | Cronograma | Consulta por inscripción, filtro de comisión de destino, cupos, ventanas y exclusión de recuperaciones ajenas; vista de ejemplo en desarrollo | Visibilidad, filtro de alternativas, ventana, estados y cálculo de cupos |
| RF23 | Académico | Servicio de recuperaciones con comisiones autorizadas y auditoría. Pantalla de alta pendiente | test_recuperacion_restringida_desde_formulario |
| RF10, RF22 | Operaciones docentes | Asignaciones existentes definen alcance; gestión y suspensión pendientes del módulo 4 | Sin implementación nueva de esos flujos |
| 12–14, 18–20 | Cambios | Esquema; motor y cupos pendientes | Origen/destino y unicidad de cambios activos |
| 15–16, 24–25 | Consultas y reportes | Pendientes | — |
| RF26–RF27 | Auditoría | Registro inmutable existente y consulta exclusiva de administradores con filtros por fecha, usuario y acción; filtros por rol y entidad pendientes de interfaz. Cobertura de escritura integral pendiente según módulos | Permisos y filtros de consulta; actor y cambios de políticas/altas/bajas |
