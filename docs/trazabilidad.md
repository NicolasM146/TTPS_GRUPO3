# Trazabilidad del esquema SCT

| RF | Módulo | Estado | Verificación |
| --- | --- | --- | --- |
| RF01 | Padrón | Importación CSV provisional, cursadas por fecha de creación descendente, identidad por legajo, inscripciones e informe por fila | UsuariosTests: orden de cursadas creadas, CSV válido, repetido, otra cátedra, esquema inválido, filas incorrectas, permisos y rollback |
| RF03 | Acceso | Registro desde padrón, envío al correo registrado y activación | UsuariosTests: registro, desconocido/activado, token vencido/usado, cuenta de baja |
| RF04–RF07 | Acceso | Login/logout, cambio y recuperación de contraseña; límites persistentes | UsuariosTests: tres roles, CSRF, contraseña actual, recuperación y sesiones |
| RF08.1–RF08.4 | Usuarios | Listado, alta con invitación, edición segura, desactivación reversible y eliminación lógica desde acciones desplegables; pills visuales de rol y estado | UsuariosTests cubre alta, edición, permisos, desactivación, eliminación lógica, auditoría y restricción de reactivación. Compilación frontend verificada con `npm run build` |
| RF17 | Padrón | Filtros por legajo, DNI, nombre y fecha de inscripción con alcance docente | UsuariosTests: búsqueda y privacidad entre cátedras |
| RF21 | Inscripciones | Baja individual o global, plazas derivadas y cancelación de SCT futuros | UsuariosTests: baja con SCT, otra cátedra vigente, idempotencia e historial |
| RF02 | Académico | Políticas por cátedra con valores opcionales heredables por unidad; auditoría distingue `RF02` de `editar_catedra` (D32, D35) | `test_politica_se_guarda_y_audita`, `test_formulario_unidad_ofrece_limites_opcionales_heredables_de_catedra`, `test_politica_opcional_de_unidad_sobrescribe_la_de_catedra` |
| RF09.1–RF09.3 | Académico | Alta (`RF09.1`), edición (`RF09.3`) y baja lógica (`RF09.2`) de actividad; turnos y recuperaciones conservan su código (D32) | `test_rf91_registrar_actividad_y_turno_con_auditoria`, `test_rf93_modificar_actividad`, `test_rf92_eliminar_actividad_baja_logica` |
| RF11 | Cronograma | Consulta por inscripción, visualización de unidad según anticipación opcional de la unidad o política heredada de cátedra, ocultamiento después de su fecha final, filtro de comisión de destino, cupos y exclusión de recuperaciones ajenas | Apertura anticipada compartida con SCT, fin de visibilidad, turnos reprogramados, filtro, permisos y cupos; `test_politica_opcional_de_unidad_sobrescribe_la_de_catedra` |
| RF23 | Académico | Alta separada de turnos habituales y recuperaciones desde el detalle de materia; la recuperación se determina por su ruta, sin casilla en el formulario. Restricción por comisiones habilitadas, separación visual y auditoría RF23 | `test_recuperacion_restringida_desde_formulario`, `test_alta_dedicada_no_muestra_casilla_y_separa_turnos`, `test_formulario_comun_ignora_intento_de_marcar_recuperacion` |
| RF10, RF22 | Operaciones docentes | Asignación docente y suspensión/cancelación de turnos o actividades con cancelación de los SCT afectados | Tests del módulo 4 (`AsignacionTests`, `SuspensionTests`) |
| RF18 | Cambios | Consulta de movimientos por alumno con filtro de fechas, página propia y enlace desde el padrón. Los datos reales dependen del módulo 3 | MovimientosTests: permisos, aislamiento por alumno, orden, fechas, cancelación y 404 |
| RF12–RF14 | Cambios | Motor de solicitud y cancelación con límite opcional de minutos por unidad o heredado de cátedra, comprobante e historial del estudiante | `tests_cambios`: `SolicitudTests`, `CancelacionPropiaTests`, `ConsultaTests`, `VistasCambiosTests`; `test_politica_opcional_de_unidad_sobrescribe_la_de_catedra` |
| RF15–RF16 | Operaciones docentes | Turnos asignados y exportación CSV del día | Tests del módulo 4 |
| RF24–RF25 | Estadísticas y alertas | Panel de métricas y panel de alertas con configuración de umbrales | EstadisticasTests, AlertasTests |
| RF26–RF27 | Auditoría | Registro inmutable; consulta exclusiva de administradores con filtros por fecha, usuario, rol, acción y entidad. Cobertura de RF02, RF09.x, RF10, RF12, RF13, RF19 y RF20 | ConsultaAuditoriaTests y pruebas de los módulos 2, 3 y 4 |



# Trazabilidad — Módulo 4 (Operaciones docentes)

Estados: **Hecho** (implementado y con pruebas escritas), **Pendiente** (falta implementar) y **Bloqueado** (depende de otro módulo).

> Las pruebas de `SCT/tests_docentes.py` están escritas pero hay que correrlas con `docker compose run --rm web python manage.py test SCT.tests_docentes`. Anotar acá el resultado real antes del PR.

| RF | Descripción | Archivos | Estado | Pruebas |
|---|---|---|---|---|
| RF15 | Consultar turnos y actividades asignados | `services/docentes.py` (`turnos_del_docente`, `turno_autorizado`, `detalle_turno`), `views/docentes.py` (`turnos`, `turno_detalle`), `templates/docentes/turnos.html`, `turno_detalle.html` | Hecho | `AlcanceTests`, `VistasTests` |
| RF16 | Exportar listado del día (CSV) | `services/docentes.py` (`esperados`, `exportar_csv`), `views/docentes.py` (`exportar`) | Hecho | `EsperadosCsvTests`, `VistasTests` |
| RF22 | Asignar docentes (fija o rotativa) | `services/docentes.py` (`asignar_docente`), `forms/docentes.py`, `views/docentes.py` (`asignaciones`), `templates/docentes/asignaciones.html` | Hecho | `AsignacionTests`, `VistasTests` |
| RF10 | Suspender o cancelar turnos y actividades | `services/sct_admin.py` (`suspender_turno_y_cancelar_sct`, `suspender_actividad_y_cancelar_sct`) | Hecho; cancela los SCT hacia el turno o actividad y deja pendientes solo si el origen sigue operativo (D16) | `SuspensionTests` |
| RF19 | Cancelar el SCT de un estudiante | `services/sct_admin.py` (`cancelar_sct_administrativo`), `views/docentes.py` | Hecho | `CancelacionTests` |
| RF20 | Crear SCT excepcional (sobrecupo) | `services/sct_admin.py` (`crear_sct_excepcional`) | Hecho | `ExcepcionalTests` |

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
| Módulo 2 | Restricciones de `AsignacionDocente` en una migración | D6 |

Resuelto: los servicios `cancelar_sct_administrativo`, `crear_sct_excepcional` y
`suspender_turno_y_cancelar_sct` viven en `services/sct_admin.py`; `efectivo` se
deriva en consulta (D23) y `reubicacion_pendiente` se define en D16.

Resuelto por el módulo 5: `ACCIONES` ya incluye `RF02`, `RF09.1`–`RF09.3`,
`RF22`, `RF10`, `RF19` y `RF20`, y el código nuevo de auditoría usa
`registrar()` (D8, D9).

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
| RF27 | Consultar auditoría con filtros por fecha, usuario, rol, acción y entidad; detalle expandible por evento | `views/auditoria.py`, `templates/auditoria/registro.html`, `static/SCT/js/detalle-auditoria.js`, `templates/usuarios/paginacion.html` | Hecho: filtros nativos, "Ver detalle" con estado anterior/actual y justificación, paginación con Primera/Última (D30, D31) | `ConsultaAuditoriaTests` (9) |
| RF18 | Movimientos de un alumno con filtro de fechas | `services/movimientos.py`, `views/movimientos.py`, `templates/movimientos/alumno.html`, enlace en el padrón | Hecho con fixtures; muestra el estado derivado (D23, D28) y los datos reales dependen del módulo 3 | `MovimientosTests` (9) |
| RF26 | Registro inmutable y cobertura de operaciones | `models/auditoria.py`, `migrations/0003_auditoria_inmutable.py`, catálogo `ACCIONES` | Infraestructura hecha; catálogo ampliado (D25), configuración de alertas auditada (D19) y emisión de RF02/RF09.x por el módulo 2 (D32) más RF10, RF12, RF13, RF19 y RF20 | `ConsultaAuditoriaTests` y pruebas de cada módulo |
| RF24 | Estadísticas de uso por período | `services/estadisticas.py`, `views/estadisticas.py`, `templates/estadisticas/panel.html` | Hecho; efectivos solo con turno terminado y no cancelados (D33), `activos` vigentes (D26) y rango inválido sin métricas (D27); el detalle por cátedra aplica la misma regla | `EstadisticasTests` (11) |
| RF25 | Panel de alertas: cupo al límite, reubicación pendiente y solicitudes fallidas recurrentes | `models/alertas.py`, `migrations/0004_configuracionalertas_intentofallidosct.py`, `services/alertas.py`, `views/alertas.py`, `templates/alertas/panel.html`, `templates/alertas/configuracion.html` | Hecho; acordeón por bloque, comisiones afectadas en la alerta de cupo (D29), configuración auditada (D19, D20) y reubicación pendiente solo con origen operativo (D16); los intentos fallidos los escribe el módulo 3 (D22) | `AlertasTests` (17) |

## Dependencias abiertas del módulo 5

| Con quién | Qué falta | Ver |
|---|---|---|
| Módulos 1 y 4 | Revisar los botones Primera/Última en el template de paginación compartido | D31 |

## Cómo verificar

```sh
docker compose run --rm web python manage.py test SCT.tests_movimientos SCT.tests_alertas SCT.tests_estadisticas SCT.tests_auditoria
docker compose run --rm web python manage.py check
docker compose run --rm web python manage.py makemigrations --check --dry-run
```

Resultado al cerrar esta etapa: **46/46 pruebas OK**, `check` sin observaciones y
sin migraciones pendientes.

# Trazabilidad — Módulo 3 (Motor de SCT y portal del estudiante)

| RF | Descripción | Archivos | Estado | Pruebas |
| --- | --- | --- | --- | --- |
| RF12 | Solicitar cambio transitorio, cupos, ventana configurable por unidad o política heredada de cátedra, y comprobante | `services/cambios.py` (`solicitar_sct`, `ventana_solicitud`, `bloquear_turnos`), `views/cambios.py` (`solicitar`, `comprobante`), `templates/cambios/comprobante.html`, `templates/cronograma/turno_alternativo.html` | Hecho (concurrencia real pendiente en PostgreSQL, D21) | `SolicitudTests`, `VistasCambiosTests`, `test_politica_opcional_de_unidad_sobrescribe_la_de_catedra` |
| RF13 | Cancelar SCT propio validando plazo configurable por unidad o heredado de cátedra y cupo en origen | `services/cambios.py` (`cancelar_sct_propio`, `origen_con_lugar`), `views/cambios.py` (`cancelar`), `templates/cambios/confirmar_cancelacion.html` | Hecho | `CancelacionPropiaTests`, `VistasCambiosTests` |
| RF14 | Consultar SCT activos e historial propio con filtro de fechas | `services/cambios.py` (`mis_cambios`, `estado_visible`, `puede_cancelar`), `forms/cambios.py` (`FiltroHistorialForm`), `views/cambios.py` (`mis_cambios`), `templates/cambios/mis_cambios.html` | Hecho | `ConsultaTests`, `VistasCambiosTests` |
| RF26 / RF25 | Auditoría `RF12`/`RF13` y registro de rechazos en `IntentoFallidoSCT` | `services/cambios.py` | Hecho (D22) | `test_solicitud_exitosa`, `test_cancelacion_exitosa`, `test_los_intentos_quedan_aunque_la_transaccion_se_revierta` |
