# AGENTS.md — Sistema de Cambios Transitorios (SCT) · FFB/UNLP

> Instrucciones operativas para Codex, Claude Code, Cursor y otros agentes de desarrollo.
> Proyecto: Sistema de Cambios Transitorios de la Cátedra de Fisiología y Física Biológica (FFB), Facultad de Ciencias Médicas, UNLP. Grupo 3, 2026.
> Framework **obligatorio: Django**. Idioma de producto, documentación y comunicaciones: **español (Argentina)**.

## 1. Misión del agente

Desarrollar, probar, documentar y mantener una aplicación web responsive que permita cambios **puntuales** de turno/comisión para una actividad concreta, sin alterar la inscripción habitual del estudiante. Implementar todos los requisitos funcionales **RF01–RF27** y no funcionales **RNF01–RNF03** del SRS, sin sacrificar seguridad, privacidad ni consistencia de cupos.

Trabajar de manera incremental y entregar código funcional, migraciones y pruebas para cada cambio. No limitarse a describir soluciones cuando se solicitó implementarlas. No declarar terminada una funcionalidad sin pruebas y sin verificar sus permisos.

### Fuentes de verdad y precedencia

1. **SRS, revisión 3**: archivo entregado `SRS.docx(1).md` (o su ubicación equivalente en `docs/`). Define el **qué** y los permisos por RF.
2. **Código real de la rama `dev`** del repositorio `https://github.com/NicolasM146/HTTPS_GRUPO3/tree/dev`: define la estructura **existente** y las herramientas ya adoptadas.
3. **Esquema conceptual inicial** `comisionesmecina_export.sql`: referencia de entidades y relaciones, **NO** una migración lista para ejecutar en Django.
4. Este `AGENTS.md`: decisiones técnicas propuestas y procedimiento cuando los documentos no precisan la implementación.

Si existe una contradicción, priorizar SRS para el comportamiento y seguridad; conservar el código útil que ya existe. Registrar discrepancias y decisiones importantes en `docs/decisiones.md` (crearlo si falta). Nunca inventar que se inspeccionó un archivo o directorio al que no se pudo acceder.

**Estado de verificación al redactar este documento:** el contenido de la rama `dev` no pudo leerse públicamente desde este entorno. Por ello las rutas y nombres de apps sugeridos aquí son **propuestas condicionales**, no una descripción verificada del repositorio. El primer paso de cualquier agente con acceso al repositorio es completar la inspección indicada abajo.

## 2. Primeros pasos obligatorios en el repositorio

Antes de escribir código:

1. Confirmar rama, cambios locales y archivos: `git status --short --branch`, `git branch --show-current`, `git ls-files`.
2. Leer `README*`, `pyproject.toml` o `requirements*.txt`, `manage.py`, configuración Django, URLs, modelos, formularios, vistas, templates, static, pruebas, Docker/Compose y CI si existen.
3. Identificar framework/versión de Python y Django, base de datos configurada, gestor de dependencias, herramientas de calidad, patrón arquitectónico, rutas y aplicaciones preexistentes.
4. Crear un pequeño mapa real de módulos y dependencias en `docs/arquitectura.md` (o actualizar el existente) **sin mover archivos innecesariamente**.
5. Ejecutar comandos de verificación ya disponibles y anotar errores **preexistentes** antes de cambiar archivos.
6. Revisar el SRS y el SQL y generar una matriz RF → módulo → estado → prueba en `docs/trazabilidad.md`.
7. Priorizar integración con el código actual: no crear un segundo proyecto Django, no reemplazar dependencias o frontend existentes por preferencia personal.

Si todavía no existe un proyecto Django, iniciarlo con una estructura convencional y aplicaciones separadas por dominio. **No crear una estructura nueva si ya hay una funcional**.

## 3. Stack y convenciones

- **Backend:** Python + Django; utilizar la versión compatible con lo que ya tenga configurado el repositorio, con soporte de seguridad vigente. No asumir una versión específica sin comprobarla.
- **Persistencia:** Django ORM y migraciones versionadas. Mantener el motor de base de datos ya elegido por el proyecto si es compatible; si aún no hay elección, recomendar PostgreSQL para producción y pruebas de concurrencia. El SQL entregado es dialecto MySQL, pero **no obliga** a usar MySQL.
- **Frontend:** seguir la implementación actual. Si no existe elección, preferir Django Templates, HTML semántico, CSS responsivo y JS progresivo. No añadir React/Vue, DRF, Celery, Redis, etc. sin necesidad demostrada.
- **Autenticación:** `django.contrib.auth`, modelo de usuario personalizado **desde la primera migración** si todavía no existe uno; si ya existe, evaluar compatibilidad y migración segura antes de modificar `AUTH_USER_MODEL`. Hashear contraseñas mediante los mecanismos de Django.
- **Configuración:** variables de entorno para claves, SMTP, dominio, DB y flags; `DEBUG=False`, `ALLOWED_HOSTS`, CSRF y cookies seguras en producción.
- **Zona horaria:** `TIME_ZONE = 'America/Argentina/Buenos_Aires'`, `USE_TZ = True`, fecha/hora con `timezone.now()`, almacenar fechas de eventos como `DateTimeField` conscientes de zona.
- **Calidad:** seguir formateador y linter existentes; en su ausencia usar Ruff con reglas acordadas, tests Django y cobertura de reglas críticas.
- **Estilo:** código claro, nomenclatura estable, convenciones PEP 8, funciones pequeñas, validaciones de dominio en servicios, mensajes de interfaz en español.
- **Git:** trabajar contra `dev` según el flujo del equipo. No hacer `push`, `merge`, `rebase`, `reset --hard` ni modificar ramas remotas sin autorización explícita. No borrar cambios ajenos.

### Arquitectura sugerida si el repositorio aún no define una

La siguiente agrupación es ilustrativa; adaptarla a apps existentes:

```text
<raiz-del-repositorio>/
├── AGENTS.md
├── manage.py
├── config/                  # settings, urls, asgi, wsgi (si aún no existe)
├── apps/
│   ├── usuarios/            # autenticación, roles, registro, padrón
│   ├── academico/           # cátedras, comisiones, unidades, actividades, turnos
│   ├── cambios/             # solicitud, cancelación, cupos, comprobantes
│   ├── docentes/            # asignaciones, listados
│   └── auditoria/           # eventos, estadísticas, alertas
├── templates/               # si se usa Django Templates
├── static/
├── tests/                   # o tests por app, según repositorio
└── docs/                    # decisiones, arquitectura, trazabilidad
```

No duplicar servicios, modelos ni pantallas ya implementadas. Evitar lógica de negocio compleja en views, `save()` de modelos o señales implícitas. Usar servicios explícitos, ej. `solicitar_sct`, `cancelar_sct`, `suspender_turno`, `importar_padron`; formularios/serializadores validan entradas y los servicios validan invariantes de negocio.

## 4. Modelo de datos: conversión y correcciones necesarias

El archivo `comisionesmecina_export.sql` fue generado por CasER para MySQL y **tiene errores de diseño** para este dominio. No ejecutarlo directamente como inicialización de Django ni reproducir sus fallos. Representarlo con modelos y migraciones Django. Estas son las decisiones de modelado objetivo, sujetas a compatibilidad con datos reales existentes:

| Entidad Django (sugerida) | Campos y relaciones esenciales | Corrección del SQL |
| --- | --- | --- |
| `Catedra` | nombre, anticipacion_minima_minutos (`PositiveIntegerField`), dias_apertura_solicitudes (`PositiveIntegerField`), cupo_maximo_defecto (`PositiveIntegerField`) | Los tres parámetros están erróneamente como `VARCHAR`. |
| `Usuario` | nombre, apellido, email único, rol, activo, password hash, legajo único **nullable para personal**, DNI nullable según los datos disponibles, fechas de alta/último acceso | El SQL obliga a legajo, DNI y último acceso en todos los roles. Usar auth de Django, no `password_hash` casero. |
| `Comision` | catedra FK, numero (único por cátedra y, si corresponde, período académico) | Quitar FK obligatoria de comisión a asignación docente: invierte la dependencia. |
| `Inscripcion` | estudiante FK, comision FK, estado activa/baja, fechas alta/baja nullable; cátedra deducida por comisión | Preservar historial de altas y bajas; impedir inscripciones activas simultáneas incompatibles en la misma cátedra. |
| `Unidad` | catedra FK, numero, fecha_inicio/fin, apertura_sct/cierre_sct `DateTimeField` o cálculo desde política | El SQL usa texto para apertura/cierre. Guardar tiempos reales; definir precedencia entre ventana por unidad y política de cátedra. |
| `TipoActividad` | nombre (TP, TdD1, TdD2, etc.), descripcion opcional | Catálogo reutilizable. |
| `Actividad` | unidad FK, tipo FK, descripcion, estado | Una actividad agrupa turnos de la misma actividad académica. |
| `Turno` | actividad FK, fecha, hora inicio/fin, aula, capacidad (`PositiveIntegerField`), estado, es_extraordinario | `cupo_maximo` no puede ser `VARCHAR`. Diferenciar **capacidad total** y límite de SCT si se necesitan ambas políticas. |
| `TurnoComision` | turno FK, comision FK, vínculo de comisión habitual/asociada al turno | **Falta en SQL**; un turno puede agrupar varias comisiones. Prohibir vínculos de cátedras distintas. |
| `TurnoComisionHabilitada` | turno extraordinario FK, comision autorizada FK | Sustituye `comisiones_extraordinarias VARCHAR`; restricción comprobable en base de datos y servidor. |
| `SCT` | estudiante FK, actividad FK opcionalmente derivada, `turno_origen` FK, `turno_destino` FK, estado, fecha_solicitud, fecha_cancelacion nullable, motivo_cancelacion nullable, es_excepcional, justificacion nullable, actor administrativo nullable | El SQL guarda **solo un turno**, no guarda el origen y obliga a datos de cancelación incluso para SCT activos. |
| `AsignacionDocente` | docente FK, catedra/comision/turno o actividad según alcance, fecha inicio-fin opcionales, tipo fija/rotativa | El SQL solo enlaza a usuario; no permite representar RF22. |
| `EventoAuditoria` | timestamp, actor FK **nullable** para procesos `Sistema`, rol_snapshot, operacion, entidad, id_entidad, antes/despues JSON nullable y sanitizado, justificacion opcional | El SQL obliga a un actor y campos antes/después. Nunca borrar en cascada eventos auditables. |
| `TokenConfirmacion` / recuperación | tokens **no almacenados en texto plano** (hash), vencimiento, consumido, usuario | Necesarios para RF03/RF07 si no se usa un mecanismo seguro equivalente del framework. |

**Sobre `posee`:** el SQL relaciona usuario y cátedra mientras que `Inscripcion` ya define la pertenencia académica. Evitar dos fuentes de verdad para la inscripción. Para docentes definir membresía/asignación de cátedra explícita; para estudiantes derivarla de inscripciones, salvo necesidad documentada.

**Sobre identificadores:** el SQL define `id` autoincremental y además `id_usuario`, `id_sct`, etc. obligatorios sin restricciones de unicidad. En Django utilizar una sola PK por modelo (`BigAutoField`) salvo que existan identificadores externos reales; si hay IDs externos, nombrarlos, documentarlos y poner restricciones de unicidad apropiadas.

**Restricciones e índices mínimos:** legajo único para estudiantes que lo poseen; email normalizado y único para cuentas según política; `(catedra, numero)` único en comisiones (incluir período si corresponde); `turno_origen != turno_destino`; misma actividad y cátedra para ambos turnos; no duplicar SCT activos del mismo estudiante para la misma actividad; FK `PROTECT`/baja lógica en datos con historia; índices por estudiante, estado, turno destino, actividad y fechas de auditoría. Implementar `CheckConstraint`/`UniqueConstraint` cuando corresponda y complementar con validación de servicio.

**Migración de datos:** si hay una base existente con registros, diseñar migraciones de esquema y de datos separadas, con respaldo, verificación de integridad y reversibilidad cuando sea posible. No eliminar tablas o columnas con datos reales sin plan de conversión. No usar `on_delete=CASCADE` para destruir historial de SCT o auditoría.

## 5. Reglas de negocio no negociables

### Inscripciones y pertenencia

- Una inscripción asocia un estudiante a una comisión habitual dentro de una cátedra. Un SCT afecta **solo una actividad y fecha**, sin reasignar la inscripción.
- El turno origen debe identificarse por la inscripción vigente y la relación comisión ↔ turno de la **actividad concreta**, no por un `turno` genérico ni por el último SCT.
- Si varias comisiones conforman un mismo turno, representar esa relación sin duplicar estudiantes en listados o cálculos.
- La baja de estudiante en una cátedra libera sus plazas regulares futuras según las reglas acordadas, sin eliminar historia ni otras inscripciones.

### Cupos (RF11–RF13, RF19–RF20)

- **No persistir un contador de cupos que se pueda desincronizar**. Calcular disponibilidad desde inscripciones activas, cupos/capacidades del turno y SCT activos (más excepciones documentadas). Si se usa un contador materializado por rendimiento, actualizarlo de forma transaccional y verificar su reconciliación.
- Para un turno regular: `ocupacion_esperada = regulares_habilitados - salidas_SCT_activas + entradas_SCT_activas`, evitando doble conteo por estudiante. `plazas_libres = capacidad_total - ocupacion_esperada`.
- El máximo configurable para **traspasos** no es automáticamente idéntico a la capacidad física del turno. Definir el tope de admisión SCT según RF02 y el campo del turno; aplicar **ambos** límites cuando sean distintos y explicitarlo en pruebas.
- Los SCT excepcionales (RF20) pueden producir sobrecupo en destino, **únicamente** por acción de docente/admin autorizada, con motivo obligatorio, actor y auditoría; el sobrecupo se muestra claramente y no habilita nuevos SCT normales.
- Al solicitar: comprobar inscripción y cuenta vigentes, actividad/cátedra, turno origen diferente de destino, actividad equivalente, estado habilitado, ventana temporal, permisos, restricciones extraordinarias, ausencia de SCT activo previo, cupo destino y coherencia del origen.
- Al cancelar un SCT propio: comprobar el límite temporal y **que efectivamente haya lugar en el origen**; si no hay, no mutar el SCT ni el cupo y devolver un error explicativo. En éxito se libera destino y se restituye origen.
- La cancelación administrativa se registra diferenciada de la voluntaria; no debe generar una ocupación imposible en el origen silenciosamente. Si no puede reubicarse, registrar y mostrar **pendiente de resolución** y alerta, conservando trazabilidad.
- Suspender/cancelar un turno impide nuevos SCT; cancelar administrativamente los afectados y registrar qué alumnos requieren reubicación. No borrar SCT históricos.
- Las operaciones deben ser **atómicas e idempotentes en lo posible**. Usar `transaction.atomic()`, `select_for_update()` sobre filas que coordinen capacidad/solicitudes (incluidos turnos con orden estable para prevenir deadlocks), restricciones de unicidad y revalidación dentro de la transacción. No confiar en verificaciones hechas solo en frontend ni en `count()` sin serialización/locking.
- No aprobar dos solicitudes simultáneas por el último cupo. Implementar prueba de concurrencia en una BD que soporte locks reales; no considerar suficiente una prueba SQLite que omita semántica de `select_for_update()`.

### Ventanas temporales y estados

- RF02 permite configurar anticipación mínima y apertura de solicitudes por cátedra; RF12 exige además unidad habilitada. Resolver vigencia con `timezone.now()` y hora local de clase. Fechas límite inclusivas/exclusivas deben quedar definidas en pruebas.
- No permitir solicitudes para turnos suspendidos/cancelados ni actividades inactivas; controlar permisos de cátedra/alcance.
- Estados de SCT explícitos (como `ACTIVO`, `EFECTIVO`, `CANCELADO_ESTUDIANTE`, `CANCELADO_ADMIN`); documentar cuándo pasa a `EFECTIVO` y **no equiparar automáticamente** actividad pasada con asistencia registrada. LUCA es externo e independiente.
- Los SCT excepcionales y turnos extraordinarios **son conceptos distintos**: uno omite límite de cupos bajo autorización; el otro restringe comisiones elegibles y sirve para recuperación.
- Los turnos extraordinarios solo son visibles/seleccionables por estudiantes cuyas comisiones estén autorizadas. No exponerlos primero en la API y luego ocultarlos en UI: filtrar también en backend.

### Auditoría (RF26–RF27)

- Escribir evento de auditoría **en la misma transacción** que cada operación auditada: RF01, RF02, RF03, RF08.2–RF08.4, RF09.1–RF09.3, RF10, RF12, RF13, RF19, RF20, RF21, RF22, RF23.
- Registrar `timestamp`, actor o `Sistema`, rol en ese momento, tipo de operación, entidad/id afectada, estados anterior/posterior sanitizados y justificación cuando corresponda.
- Auditoría **append-only**: ninguna ruta, panel de Django Admin o servicio permite editar o borrar eventos. Proteger con permisos DB o mecanismo adicional cuando sea viable; el bloqueo en interfaz por sí solo no garantiza inmutabilidad.
- Nunca registrar contraseñas, tokens de confirmación, credenciales SMTP, cookies, cabeceras de autorización ni datos sensibles innecesarios.
- RF27 es exclusivo de admin, con filtros por fechas, actor, rol, operación y entidad; mantener auditoría al eliminar lógicamente cuentas.

## 6. Autenticación, autorización y privacidad

Roles: `ESTUDIANTE`, `DOCENTE`, `ADMINISTRADOR`. El superusuario técnico Django **no** implica automáticamente permisos de aplicación en rutas públicas. Autorizar **cada operación en servidor**, no solo en templates.

| Requisitos | Estudiante | Docente | Administrador |
| --- | --- | --- | --- |
| RF01 importar padrón, RF02 configurar cátedra | — | Sí, cátedras asignadas | Sí |
| RF03 primer registro | Sí, solo legajo presente en padrón | — | — |
| RF04–RF07 sesión y contraseñas | Propia cuenta | Propia cuenta | Propia cuenta |
| RF08.1–RF08.4 usuarios | — | — | Sí |
| RF09–RF10 actividades/suspensión | — | Sí, dentro de su alcance | Sí |
| RF11–RF14 consulta/solicitud/cancelación SCT | Sí, solo datos propios y elegibles | — | — |
| RF15–RF17 turnos, exportación, padrón | — | Sí, dentro de su alcance | Sí |
| RF18 historial de un alumno | — | — | Sí |
| RF19–RF20 cancelar/crear SCT administrativo | — | Sí, dentro de su alcance | Sí |
| RF21 baja, RF22 asignar docentes | — | — | Sí |
| RF23 turno extraordinario | — | Sí, dentro de su alcance | Sí |
| RF24–RF27 estadísticas, alertas y auditoría | — | — | Sí |

- **RF03:** validar que el legajo existe en padrón, que no tiene cuenta activa y mandar enlace de activación a **correo ya registrado**. No confiar en el email informado por el solicitante. Tokens de un solo uso y con vencimiento.
- **RF04:** error genérico ante credenciales inválidas; controlar cuentas inactivas; aplicar límites a intentos abusivos; no filtrar si el legajo/email existe.
- **RF05–RF06:** cerrar sesión e invalidarla; cambio de contraseña exige contraseña actual y confirmación de nueva.
- **RF07:** aunque una frase del SRS dice “autenticado”, ocurre desde la pantalla de acceso y por lo tanto el flujo debe ser **anónimo**, con respuesta que no revele existencia de cuentas y enlace temporal seguro al correo registrado.
- **RF08:** alta de administradores/docentes por admin con proceso de activación o generación segura de contraseña; jamás enviar claves en texto plano por correo. Baja de usuarios **lógica**.
- Aplicar permisos por **cátedra y asignación del docente**, no solo por rol global. El estudiante solo ve sus SCT y datos necesarios para gestionar sus turnos; docente/admin ven datos del padrón autorizados (RNF03).
- Proteger mutaciones con CSRF si se usan sesiones/cookies; prevenir IDOR (acceso a registros cambiando IDs), XSS, SQL injection y CSV formula injection (escapar celdas peligrosas en exportaciones).
- Validar tamaño, columnas, encoding y tipo de archivo CSV; procesar errores por fila sin volcar información privada en logs públicos.
- Poner credenciales y claves fuera de Git, con `.env.example` sin secretos; usar HTTPS en despliegue.

## 7. Alcance funcional por módulo y criterios de aceptación

| Módulo/flujo | Requisitos SRS | Resultado comprobable |
| --- | --- | --- |
| Padrón | RF01, RF17, RF21 | CSV SIU importable, idempotente, errores por fila, vínculo estudiante–cátedra–comisión; búsqueda y baja controladas. |
| Configuración y cronograma | RF02, RF09, RF10, RF11, RF23 | Reglas editables por cátedra, unidades/actividades/turnos, suspensiones, cupos, turnos extraordinarios restringidos. |
| Acceso y usuarios | RF03–RF08.4 | Primer ingreso, activación por mail, login/logout, cambio/reset de clave, CRUD con baja lógica y roles. |
| Cambios transitorios | RF12–RF14, RF19–RF20 | Solicitud atómica con comprobante, cancelación validada, historial, cancelaciones administrativas y sobrecupo excepcional auditado. |
| Docentes | RF15–RF16, RF22 | Turnos asignados, nómina del día CSV (nombre, apellido, legajo, regular/externo), asignaciones fijas/rotativas. |
| Estadísticas y alertas | RF18, RF24–RF25 | Historia y métricas por período, cancelaciones desagregadas; alertas de cupo, suspensión y fallos recurrentes. |
| Auditoría | RF26–RF27 | Registro inmutable, consistente y filtrable por admin. |

**RF01 — CSV:** el resumen del SRS menciona nombre, apellido, legajo y email; el RF detallado **también exige comisión**. Implementar importador con esquema configurable/adaptador para el CSV real de SIU-Guaraní; mientras no se disponga de ejemplo oficial, admitir columnas validadas `legajo`, `apellido`, `nombre`, `correo/email`, `comision` y documentar esta hipótesis. Evitar reemplazar la comisión de estudiantes ya existentes sin verificar inscripciones y período académico.

**RF16 — exportación:** obtener regulares esperados descontando salidas SCT activas; agregar entradas SCT activas. No listar por duplicado un estudiante. Para extraordinarios aplicar reglas de elegibilidad y asignación específicas. La exportación es expectativa de asistencia, **no** registro LUCA.

**RF24 — indicadores:** total solicitados = todos los SCT creados (incluidos forzados); cancelados por estudiante y cancelados administrativamente se distinguen por causa; efectivos según definición documentada y reconciliable con registros históricos. Evitar sumar acumuladores manipulables cuando pueden derivarse de los eventos/SCT.

**RF25 — alertas:** cupo al límite, turnos suspendidos con pendientes y fallos recurrentes de solicitud. Definir umbrales configurables o documentados; no registrar indiscriminadamente datos personales en alertas.

## 8. Prioridad de implementación

En ausencia de un backlog vigente del equipo, trabajar en esta secuencia **sin reimplementar lo ya existente**:

1. Auditoría inicial del repositorio, trazabilidad RF y entorno reproducible.
2. Modelo de datos corregido, migraciones y tests de restricciones/relaciones.
3. Cuentas, padrón, inscripción, roles y alcance por cátedra (RF01, RF03–RF08, RF17, RF21).
4. Cátedras, unidades, actividades, turnos, asignaciones docentes, políticas y turnos extraordinarios (RF02, RF09–RF11, RF22–RF23).
5. Motor transaccional de SCT, cupos, comprobantes, cancelaciones y excepciones (RF12–RF14, RF19–RF20).
6. Vistas y exportaciones para docentes (RF15–RF16).
7. Auditoría integral desde cada operación, historial, estadísticas y alertas (RF18, RF24–RF27); incorporar eventos desde el principio, no como parche final.
8. Integración end-to-end, seguridad, accesibilidad, rendimiento, documentación y despliegue.

Cada iteración debe incluir backend + interfaz (si corresponde) + tests + permisos + auditoría + migración + documentación y quedar operativa antes de abrir otra vertical demasiado grande.

## 9. Pruebas obligatorias

Usar el test runner establecido por el repo (`manage.py test` o `pytest-django`, si ya existe). Añadir `TestCase`/`TransactionTestCase` o sus equivalentes.

**Casos mínimos que no pueden faltar:**

1. Alta desde padrón con legajo existente, legajo inexistente y cuenta ya activada; confirmación expirada/usada; restauración de contraseña.
2. Permisos cruzados estudiante/docente/admin; docente de otra cátedra; acceso a SCT de otro estudiante; exportación sin permiso.
3. Importación CSV válida, faltan columnas, fila inválida, duplicados, cambios de comisión e importación repetida sin duplicar inscripción.
4. Solicitar SCT exitoso; actividad incorrecta; mismo origen/destino; sin cupo; fuera de ventana; turno suspendido; unidad cerrada; cuenta o inscripción inactiva.
5. Dos solicitudes concurrentes disputando el último lugar: **solo una aprobada**.
6. Cancelación propia exitosa; sin lugar en origen; fuera de ventana; SCT ya cancelado; intento de cancelar SCT ajeno.
7. SCT administrativo excepcional con sobrecupo y motivo; usuario no autorizado; cancelación administrativa sin lugar en origen, con seguimiento explícito.
8. Turno extraordinario visible y utilizable por comisiones permitidas, invisible/denegado para no permitidas (backend y frontend).
9. Turno suspendido cancela los SCT afectados, notifica/cambia estados y emite alertas sin perder eventos.
10. CSV de asistencia correcto con regulares, salidas y entradas; sin duplicados; caracteres especiales y CSV injection.
11. Métricas coherentes frente a altas/cancelaciones, auditadas y filtrables; auditoría no editable/borrable desde rutas ni admin.
12. UI responsive y navegable con teclado; formularios con errores claros; pruebas de seguridad habituales Django.

Usar fábricas/fixtures pequeñas con cátedras, comisiones, estudiantes, turnos y SCT; no subir padrón real a Git. Pruebas de lógica de dominio deben ser independientes de presentación.

### Comandos de validación (si existen las herramientas correspondientes)

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test
python manage.py check --deploy   # antes de producción: revisar advertencias según entorno
# Si el repo usa pytest/ruff:
pytest
ruff check .
```

No ejecutar `makemigrations` de forma automática en despliegue: **crear y versionar migraciones en desarrollo**, y aplicar las aprobadas con `migrate`. Correr comandos con el entorno y gestor de dependencias que ya use el repositorio. Si no se pueden ejecutar, informar exactamente qué falta; no reportar “tests pasan” por suposición.

## 10. Reglas para cambios, documentación y entregas

- Antes de modificar, inspeccionar los archivos afectados y buscar patrones equivalentes en la base actual.
- Descomponer tareas grandes en pasos ejecutables, priorizando un resultado útil y testeado en cada paso.
- No instalar dependencias ni crear infraestructura por conveniencia; justificar las nuevas.
- No reescribir todo el proyecto, reorganizar carpetas, cambiar la BD o introducir arquitecturas nuevas sin motivo funcional.
- Usar migraciones Django para el esquema; no corregir modelos a mano directamente en la base productiva.
- Nunca tocar datos reales, credenciales, servidores externos, Git remoto o servicios pagos sin aprobación específica.
- Crear `docs/decisiones.md` si hay ambigüedades relevantes: problema, alternativas, decisión provisional y efecto en RF/tests.
- Registrar la trazabilidad entre cada PR/commit funcional y RF correspondientes. Conservar los identificadores exactos del SRS.
- Comentarios y documentación en español; nombres técnicos en inglés o español **consistentes con el repo**, sin mezclas arbitrarias.
- En cada entrega resumir: qué se implementó, archivos tocados, migraciones, RF cubiertos, pruebas ejecutadas y resultado, pendientes, riesgos y decisiones asumidas.

### Definición de terminado (DoD)

Una tarea está terminada **solo si**:

- Cumple el RF y los flujos de error previstos.
- Tiene autorización y validación backend, además de tratamiento seguro de datos.
- Mantiene integridad referencial, cupos y auditoría bajo concurrencia cuando corresponda.
- Incluye tests del caso exitoso, rechazo, permisos y casos límite.
- Incluye migraciones aplicables a una base nueva y compatibles con datos existentes.
- No rompe funcionalidades anteriores ni contiene secretos.
- Cuenta con documentación mínima y evidencia verificable de pruebas, o bloqueo explícito si el ambiente no permite correrlas.

## 11. Aspectos del SRS que requieren decisión consciente

**No bloquear el desarrollo entero por estas dudas**. Implementar la alternativa segura más conservadora, documentarla y evitar suponer definiciones institucionales no especificadas:

1. **CSV real SIU-Guaraní:** columnas exactas/encoding/comisión todavía no confirmadas; usar adaptador configurable y fixtures sintéticas.
2. **Capacidad vs cupo máximo de SCT:** distinguir aforo total del turno y límite de transferencias; definir cómo interactúan sin exceder capacidad por vía normal.
3. **Docentes y cátedras:** pueden administrar ciertas entidades según la matriz de RF, pero solo dentro del alcance asignado; RF22 continúa exclusivo del administrador.
4. **Cancelación administrativa sin vacante en origen:** no inventar una restitución imposible; crear estado/seguimiento de reubicación pendiente y mostrar alerta al personal.
5. **Momento de “SCT efectivo”:** no inferir asistencia por el mero avance del tiempo; establecer regla de efectividad documentada, separada de LUCA.
6. **Período académico/año:** el SRS cita cursada anual; si se reutilizan números de comisiones y unidades entre ciclos, incluir período/edición para que no colisionen claves e historiales.
7. **DNI:** RF17 permite buscar por DNI, pero la importación CSV no garantiza traerlo; tratarlo como dato opcional sin exigirlo en primer ingreso.
8. **Correo inicial:** la interfaz menciona “envío de contraseña”, pero los RF03/RF07 exigen enlaces. Elegir confirmación/restablecimiento con enlace de un uso, nunca contraseña en texto plano.

## 12. Instrucción de arranque para agentes

Al recibir una tarea sobre este proyecto:

> Verificá el estado real de la rama `dev`, leé el SRS y este `AGENTS.md`, inspeccioná modelos y migraciones, identificá los RF implicados y realizá el cambio mínimo completo usando Django y la estructura existente. Protegé cupos, inscripciones, permisos, historial y auditoría. Agregá tests; ejecutá las validaciones disponibles; explicá resultados y bloqueos sin afirmar cosas que no comprobaste. Si encontrás una ambigüedad, adoptá la opción conservadora documentándola en `docs/decisiones.md` y continuá con lo que pueda implementarse de forma segura.

---

**Referencias originales:** SRS, revisión 3 — “Sistema de Cambios Transitorios (SCT) – FFB”, Grupo 3 (2026); diseño SQL exportado por CasER 4.0 (`comisionesmecina_export.sql`); repositorio de trabajo `NicolasM146/HTTPS_GRUPO3`, rama `dev`.
