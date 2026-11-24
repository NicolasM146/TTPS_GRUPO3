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
| RF11 | Cronograma | Consulta por inscripción, apertura de la unidad siguiente el día de cierre, filtro de comisión de destino, cupos y exclusión de recuperaciones ajenas | Límite de fecha, visibilidad de unidades y turnos reprogramados, filtro, permisos y cupos |
| RF23 | Académico | Servicio de recuperaciones con comisiones autorizadas y auditoría. Pantalla de alta pendiente | test_recuperacion_restringida_desde_formulario |
| RF10, RF22 | Operaciones docentes | Asignaciones existentes definen alcance; gestión y suspensión pendientes del módulo 4 | Sin implementación nueva de esos flujos |
| RF18 | Cambios | Consulta de movimientos por alumno con filtro de fechas, página propia y enlace desde el padrón. Los datos reales dependen del módulo 3 | MovimientosTests: permisos, aislamiento por alumno, orden, fechas, cancelación y 404 |
| 12–14, 19–20 | Cambios | Esquema; motor y cupos pendientes | Origen/destino y unicidad de cambios activos |
| 15–16, 24–25 | Consultas y reportes | Pendientes | — |
| RF26–RF27 | Auditoría | Registro inmutable; consulta exclusiva de administradores con filtros por fecha, usuario, rol, acción y entidad. Cobertura de escritura de RF10/RF12/RF13/RF19/RF20 pendiente de los módulos 3 y 4 | ConsultaAuditoriaTests: permisos, filtros, etiquetas y fechas |



# Trazabilidad — Módulo 4 (Operaciones docentes)

Estados: **Hecho** (implementado y con pruebas escritas), **Pendiente** (falta implementar) y **Bloqueado** (depende de otro módulo).

> Las pruebas de `SCT/tests_docentes.py` están escritas pero hay que correrlas con `docker compose run --rm web python manage.py test SCT.tests_docentes`. Anotar acá el resultado real antes del PR.

| RF | Descripción | Archivos | Estado | Pruebas |
|---|---|---|---|---|
| RF15 | Consultar turnos y actividades asignados | `services/docentes.py` (`turnos_del_docente`, `turno_autorizado`, `detalle_turno`), `views/docentes.py` (`turnos`, `turno_detalle`), `templates/docentes/turnos.html`, `turno_detalle.html` | Hecho | `AlcanceTests`, `VistasTests` |
| RF16 | Exportar listado del día (CSV) | `services/docentes.py` (`esperados`, `exportar_csv`), `views/docentes.py` (`exportar`) | Hecho | `EsperadosCsvTests`, `VistasTests` |
| RF22 | Asignar docentes (fija o rotativa) | `services/docentes.py` (`asignar_docente`), `forms/docentes.py`, `views/docentes.py` (`asignaciones`), `templates/docentes/asignaciones.html` | Hecho | `AsignacionTests`, `VistasTests` |
| RF10 | Suspender o cancelar turnos y actividades | — | Bloqueado: servicio del módulo 3 | — |
| RF19 | Cancelar el SCT de un estudiante | — | Bloqueado: servicio del módulo 3 | — |
| RF20 | Crear SCT excepcional (sobrecupo) | — | Bloqueado: servicio del módulo 3 | — |

## Requisitos transversales

| Requisito | Cómo se cubre | Estado |
|---|---|---|
| RF26 (auditoría de RF22) | `registrar(..., "RF22")` en la misma transacción | Hecho |
| RNF02 (permisos por rol) | `restringida()` y `exigir_admin()` en vista y servicio | Hecho |
| RNF03 (privacidad) | Solo docente y administrador acceden a los listados | Hecho |
| RNF01 (responsive) | Tablas dentro de `tabla-scroll` | Para revisar en pantalla chica |

## Dependencias externas abiertas

| Con quién | Qué falta | Ver |
|---|---|---|
| Módulo 3 | Servicios `cancelar_sct_administrativo`, `crear_sct_excepcional`, `suspender_turno_y_cancelar_sct`; definir "efectivo" y `reubicacion_pendiente` | D3, D4, D7 |
| Módulo 2 | Restricciones de `AsignacionDocente` en una migración | D6 |

Resuelto por el módulo 5: `ACCIONES` ya incluye `RF22`, `RF10`, `RF19` y `RF20`,
y el código nuevo de auditoría usa `registrar()` (D8, D9).

## Cómo verificar

```sh
docker compose run --rm web python manage.py check
docker compose run --rm web python manage.py makemigrations --check --dry-run
docker compose run --rm web python manage.py test SCT.tests_docentes
docker compose run --rm web python manage.py test SCT
```

# Trazabilidad — Módulo 5 (auditoría, movimientos y panel)

| RF | Descripción | Archivos | Estado | Pruebas |
|---|---|---|---|---|
| RF27 | Consultar auditoría con filtros por fecha, usuario, rol, acción y entidad | `views/auditoria.py`, `templates/auditoria/registro.html` | Hecho | `ConsultaAuditoriaTests` |
| RF18 | Movimientos de un alumno con filtro de fechas | `services/movimientos.py`, `views/movimientos.py`, `templates/movimientos/alumno.html`, enlace en el padrón | Hecho con fixtures; los datos reales dependen del módulo 3 | `MovimientosTests` |
| RF26 | Registro inmutable y cobertura de operaciones | `models/auditoria.py`, `migrations/0003_auditoria_inmutable.py`, catálogo `ACCIONES` | Infraestructura hecha; cobertura de RF10, RF12, RF13, RF19 y RF20 pendiente de los módulos 3 y 4 | `ConsultaAuditoriaTests` y pruebas de cada módulo |
| RF24 | Estadísticas de uso | — | Bloqueado: módulo 3 | — |
| RF25 | Panel de alertas | — | Bloqueado: módulo 3 y acuerdo de umbrales | — |
