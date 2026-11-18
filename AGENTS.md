# AGENTS.md — Sistema de Cambios Transitorios (SCT) · FFB/UNLP

> Instrucciones operativas para Codex, Claude Code, Cursor y otros agentes de desarrollo.
> Proyecto: Sistema de Cambios Transitorios de la Cátedra de Fisiología y Física Biológica (FFB), Facultad de Ciencias Médicas, UNLP. Grupo 3, 2026.
> Framework **obligatorio: Django**. Idioma de producto, documentación y comunicaciones: **español (Argentina)**.

## 0. Documento autocontenido: instrucciones de interpretación

**Este `AGENTS.md` contiene en sus anexos el texto completo del SRS revisión 3 y el esquema SQL de referencia.** Para conocer los requisitos del SCT no se necesita tener esos archivos originales por separado: toda la especificación textual está reproducida en el **Anexo A**, y el esquema SQL original en el **Anexo B**. Las imágenes de firmas de aprobación no forman parte de las reglas funcionales y se omiten; se preservan sus nombres en el texto.

**Jerarquía interna:**

1. **Anexo A — SRS revisión 3 (transcripción textual):** autoridad sobre requisitos, roles, interfaces y alcance. Sus frases y números de RF conservan prioridad sobre recomendaciones de implementación.
2. **Anexo B — SQL original:** referencia fiel del esquema entregado, **no** modelo validado ni migración Django; contiene defectos señalados en la sección de modelado.
3. **Secciones 1–12 — Guía de desarrollo:** decisiones de ingeniería propuestas y flujo de trabajo. Pueden ajustarse para cumplir el SRS y el código vigente sin cambiar los requisitos institucionales.
4. **Sección 13 — Responsabilidades del equipo:** reparto de trabajo recomendado, no modificación de permisos ni de las reglas del SRS.

**No hay que buscar otro documento para entender las reglas conocidas del proyecto.** Sin embargo, este archivo no puede aportar información que **la propia SRS deja pendiente** (por ejemplo, formato CSV real), ni reemplazar la inspección del código del repositorio. Los puntos sin definir están marcados expresamente: **no inventar decisiones institucionales**.

## 1. Misión del agente

Desarrollar, probar, documentar y mantener una aplicación web responsive que permita cambios **puntuales** de turno/comisión para una actividad concreta, sin alterar la inscripción habitual del estudiante. Implementar todos los requisitos funcionales **RF01–RF27** y no funcionales **RNF01–RNF03** del SRS, sin sacrificar seguridad, privacidad ni consistencia de cupos.

Trabajar de manera incremental y entregar código funcional, migraciones y pruebas para cada cambio. No limitarse a describir soluciones cuando se solicitó implementarlas. No declarar terminada una funcionalidad sin pruebas y sin verificar sus permisos.

### Fuentes de verdad y precedencia

1. **SRS, revisión 3, reproducido íntegramente en el Anexo A**: define el **qué** y los permisos por RF, sin necesidad del archivo fuente separado.
2. **Código real de la rama `dev`** del repositorio `https://github.com/NicolasM146/HTTPS_GRUPO3/tree/dev`: define la estructura **existente** y las herramientas ya adoptadas; debe inspeccionarse para editar el proyecto real.
3. **Esquema conceptual inicial reproducido en el Anexo B** (`comisionesmecina_export.sql`): referencia de entidades y relaciones, **NO** una migración lista para ejecutar en Django.
4. Las secciones operativas de este `AGENTS.md`: decisiones técnicas propuestas cuando el SRS no precisa la implementación.

Si existe una contradicción, priorizar SRS para el comportamiento y seguridad; conservar el código útil que ya existe. Registrar discrepancias y decisiones importantes en `docs/decisiones.md` (crearlo si falta). Nunca inventar que se inspeccionó un archivo o directorio al que no se pudo acceder.

**Estado de verificación al redactar este documento:** el contenido de la rama `dev` no pudo leerse públicamente desde este entorno. Por ello las rutas y nombres de apps sugeridos aquí son **propuestas condicionales**, no una descripción verificada del repositorio. El primer paso de cualquier agente con acceso al repositorio es completar la inspección indicada abajo.

## 2. Primeros pasos obligatorios en el repositorio

Antes de escribir código:

1. Confirmar rama, cambios locales y archivos: `git status --short --branch`, `git branch --show-current`, `git ls-files`.
2. Leer `README*`, `pyproject.toml` o `requirements*.txt`, `manage.py`, configuración Django, URLs, modelos, formularios, vistas, templates, static, pruebas, Docker/Compose y CI si existen.
3. Identificar framework/versión de Python y Django, base de datos configurada, gestor de dependencias, herramientas de calidad, patrón arquitectónico, rutas y aplicaciones preexistentes.
4. Crear un pequeño mapa real de módulos y dependencias en `docs/arquitectura.md` (o actualizar el existente) **sin mover archivos innecesariamente**.
5. Ejecutar comandos de verificación ya disponibles y anotar errores **preexistentes** antes de cambiar archivos.
6. Revisar los anexos A (SRS completo) y B (SQL original) de **este archivo** y generar una matriz RF → módulo → estado → prueba en `docs/trazabilidad.md`.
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

> Verificá el estado real de la rama `dev`, leé los anexos A (SRS) y B (SQL) de este `AGENTS.md`, inspeccioná modelos y migraciones, identificá los RF implicados y realizá el cambio mínimo completo usando Django y la estructura existente. Protegé cupos, inscripciones, permisos, historial y auditoría. Agregá tests; ejecutá las validaciones disponibles; explicá resultados y bloqueos sin afirmar cosas que no comprobaste. Si encontrás una ambigüedad, adoptá la opción conservadora documentándola en `docs/decisiones.md` y continuá con lo que pueda implementarse de forma segura.

---

**Documentos incorporados íntegramente como texto:** SRS revisión 3 y SQL CasER 4.0; repositorio de trabajo `NicolasM146/HTTPS_GRUPO3`, rama `dev` (no inspeccionada al redactar).

## 13. División del trabajo entre cinco integrantes (recomendada)

La propiedad de una app significa **responsabilidad de implementación y revisión**, nunca exclusividad de acceso funcional: los permisos siguen exclusivamente el SRS (Anexo A). Cada integrante desarrolla **modelos que le corresponden, servicios, validaciones, vistas, templates, pruebas y documentación** de su funcionalidad, evitando tocar archivos ajenos.

| Integrante / módulo | Entrega funcional autocontenida | RF principales | App propuesta |
| --- | --- | --- | --- |
| 1 — Usuarios y padrón | Alta/activación de cuentas, login/logout, contraseñas, administración de usuarios, importación SIU-Guaraní, padrón, inscripciones y bajas. | RF01, RF03–RF08.4, RF17, RF21 | `usuarios` |
| 2 — Gestión académica | Cátedras y parámetros, unidades, comisiones, actividades, turnos ordinarios y extraordinarios, cronograma y acceso a turnos habilitados. | RF02, RF09.1–RF09.3, RF11, RF23 | `academico` |
| 3 — Motor SCT y portal estudiante | Cupos, solicitud, comprobante, historial propio, cancelación propia y servicios transaccionales reutilizables. | RF12–RF14 y servicios usados por RF10, RF19–RF20 | `cambios` |
| 4 — Operaciones docentes | Asignación docente, consultas, listado esperado CSV, suspensión, cancelación administrativa y SCT excepcional; **llamando a servicios del integrante 3**. | RF10, RF15–RF16, RF19–RF20, RF22 | `docentes` |
| 5 — Auditoría, alertas y estadísticas | API de registro histórico, consulta de movimientos, panel de métricas, alertas y consulta de bitácora. | RF18, RF24–RF27 | `auditoria` |

**Interfaces acordadas antes de desarrollo paralelo:** (1) integrante 1 es dueño del modelo de usuario, roles e inscripciones; (2) integrante 2 es dueño de `Turno`, `Comision`, `Actividad`, estados y parámetros; (3) integrante 3 es dueño de `SCT` y de toda mutación de SCT/cupos; (4) integrante 4 no actualiza SCT ni cupos manualmente; (5) integrante 5 define una API común de auditoría invocada por todos. Los modelos `AsignacionDocente` pertenecen al 4. Todos deben respetar ámbito de cátedra, control de permisos y los mismos estados enumerados.

**Contratos ilustrativos** (ajustar firmas a modelos y estructura existentes):

```python
# cambios/services.py
solicitar_sct(estudiante, turno_destino)
cancelar_sct_propio(estudiante, sct)
cancelar_sct_administrativo(actor, sct, motivo)
crear_sct_excepcional(actor, estudiante, turno_destino, justificacion)
suspender_turno_y_cancelar_sct(actor, turno, motivo)

# auditoria/services.py
registrar_evento(actor, operacion, entidad, estado_anterior=None, estado_posterior=None)
```

**Ramas propuestas:** `feature/usuarios-padron`, `feature/academico`, `feature/sct`, `feature/docentes`, `feature/auditoria-estadisticas`; integrar mediante PR a `dev`. Antes de ramificar, acordar esquema de modelos y referencias FK, política de nombres, permisos y estados; integrar migraciones iniciales de usuarios/academico temprano. Cada PR debe incluir pruebas y una sola frontera principal de archivos. Un responsable designado administra `settings.py`, `urls.py` global y dependencias compartidas mediante PR revisados; no hacer commits simultáneos sobre esos archivos. Usar servicios públicos en vez de imports de vistas ajenas o señales ocultas.

**Orden de integración:** modelos base (1 y 2) + API auditoría (5); luego motor SCT (3); luego operaciones docentes (4); finalmente completar métricas y reportes (5), con auditoría presente desde el inicio. Se permite trabajo en paralelo con fixtures/factories sin bloquear funcionalidades.

## Anexo A — SRS revisión 3 (texto íntegro de la especificación)

> **Transcripción del SRS entregado**, conservando su redacción y la numeración original (incluidas discrepancias como RF9.x/RF09.x). Sólo se omiten los archivos binarios incrustados de las imágenes de firmas, que no contienen requisitos de software. Si una recomendación anterior contradice un requisito siguiente, **prevalece este anexo**.



**Especificación de Requisitos de Software (SRS)**

Proyecto: Sistema de Cambios Transitorios (SCT) – FFB

*Cátedra de Fisiología y Física Biológica – Facultad de Ciencias Médicas (UNLP)*

Revisión: 3

Preparado por: Grupo 3

Grupo 3 – 2026

**Especificación de Requisitos de Software (SRS)**

**1\) Introducción**

***a. Propósito y alcance***

El propósito de este documento es especificar los requisitos del software, tanto funcionales como no funcionales, para el Sistema de Cambios Transitorios (SCT) de la cátedra de Fisiología y Física Biológica (FFB), de la Facultad de Ciencias Médicas de la UNLP.

Está dirigido a Germán Galli (Jefe de Sistemas) y a Carlos Valverde (Profesor Adjunto de FFB), referentes institucionales del proyecto, y al equipo de desarrollo: Santiago Brea, Nicolas Reyna, Alexis Arteaga, Nicolas Muñoz y Manuel Haro . Este documento es fundamental para coordinar la planificación, diseño e implementación del proyecto.

***b. Definiciones, acrónimos y abreviaturas a considerar***

**Admin. \- Administrador:** Usuario del sistema que posee permisos para gestionar el padrón, el cronograma, los cambios transitorios, las configuraciones de la cátedra, mantenimiento, configuración y control general del sistema.

**API:** Interfaz de Programación de Aplicaciones. Conjunto de reglas que permite la comunicación entre el frontend y el backend.

**Comisión:** Grupo permanente al que pertenece un estudiante para cursar la asignatura.

**Cupo:** Cantidad de lugares disponibles en un turno para recibir estudiantes mediante un cambio transitorio.

**Docente:** Usuario que puede consultar la información de sus turnos y exportar los listados de asistencia esperada.

**Estudiante:** Usuario cargado previamente en el padrón, que puede solicitar y cancelar cambios transitorios de comisión.

**Hardware:** Los elementos físicos que componen un sistema informático, computadora o dispositivo electrónico.

**Interfaz:** Medio de interacción entre dos sistemas o entre un usuario y un sistema, que define cómo se comunican.

**Legajo:** Número de identificación único de cada estudiante, utilizado como usuario de acceso al sistema.

**LUCA:** Libro Único de Control de Asistencia. Sistema que utiliza la cátedra para registrar la asistencia de los estudiantes, independiente del SCT.

**Multiplataforma:** Enfoque de diseño que prioriza la experiencia en dispositivos móviles por sobre la de escritorio.

**Requisito funcional:** Especificación de una función o comportamiento que el sistema debe realizar.

**Requisito no funcional:** Restricción o cualidad del sistema que define cómo debe funcionar.

**RF:** Requisito Funcional

**RNF:** Requisito No Funcional 

**Servidor SMTP:** Servidor de protocolo de transferencia simple de correo (*Simple Mail Transfer Protocol*), encargado de gestionar el envío y enrutamiento de correos electrónicos salientes del sistema. 

**SCT:** Sistema/Solicitud de Cambio Transitorio. Cambio puntual y momentáneo de comisión, solicitado por un estudiante para una única actividad y fecha determinada, sin modificar su comisión de origen.

**SIU-Guaraní:** Sistema académico institucional del cual se obtiene el padrón oficial de estudiantes inscriptos en la asignatura.

**Software:** Programas y aplicaciones que se ejecutan en un sistema informático, computadora o dispositivo electrónico.

**SRS:** Documento de Especificación de Requisitos de Software, que define claramente las funcionalidades, restricciones y comportamiento del sistema.

**TdD:** Taller de Discusión (TdD1 y TdD2), actividades de cada unidad temática.

**TP:** Trabajo Práctico, una de las actividades de cada unidad temática.

**Turno:** Franja horaria en la que se dicta una actividad, compuesta por la combinación de una o más comisiones ("grupo").

**Turno extraordinario:** Turno especial, creado para recuperar una actividad suspendida o excepcional, con inscripción restringida a determinadas comisiones.

**Unidad temática:** Período de dos semanas en el que se agrupan las actividades de la cursada anual de FFB.

***c. Referencias***

| Nombre Documento | Fecha | Autor |
| :---- | :---- | :---- |
| Entrevista 1 | 17/09/2026 | Grupo 3 |
| Entrevista 2 | 24/09/2026 | Grupo 3 |
| FFB \- Sistema de Cambios Transitorios | N/D | Cátedra de FFB (Carlos Valverde) |

**2\) Descripción general**

***a. Resumen de la idea del producto***

El producto consiste en una aplicación web (WebApp), con enfoque multiplataforma. Su enfoque multiplataforma radica en que es accesible desde cualquier sistema operativo y dispositivo (computadoras, tabletas y smartphones) mediante una interfaz con diseño responsivo que se adapta dinámicamente a la pantalla, permitiendo realizar gestiones tanto en movilidad como desde un entorno de escritorio. Al tratarse de una solución web, no requiere la instalación de aplicaciones nativas y es plenamente compatible con cualquier navegador estándar moderno.

La aplicación digitaliza y centraliza el Sistema de Cambios Transitorios (SCT) de la cátedra de FFB. Permite a los estudiantes que no puedan asistir a su comisión habitual solicitar, de forma temporal y para una única actividad, el traspaso a otro turno de comisión que cuente con cupo disponible, sin que esto modifique su comisión de origen.

Los estudiantes acceden al sistema mediante su número de legajo, previamente cargado a partir del padrón oficial exportado desde SIU-Guaraní. Pueden consultar las actividades habilitadas, solicitar un cambio transitorio, consultar sus SCT activos y cancelarlos dentro de la ventana de tiempo permitida, configurable por el administrador de cada cátedra.

El sistema calcula automáticamente el cupo disponible de cada turno en base a la cantidad de estudiantes propios, los cambios recibidos y los cambios emitidos, aprobando la solicitud de forma automática cuando existe cupo. Antes de permitir una cancelación, valida que la comisión de origen del estudiante todavía tenga lugar disponible. Además, contempla la creación de turnos restringidos a determinadas comisiones, para recuperar actividades suspendidas (por ejemplo, por un paro o un problema edilicio). Los turnos extraordinarios permiten la creación de una actividad accesible únicamente para las comisiones especificadas al momento de su creación. Tienen como objetivo reemplazar actividades que fueron suspendidas o canceladas por motivos excepcionales.

Los docentes pueden consultar quiénes asistirán a sus turnos y exportar el listado del día, diferenciando a los estudiantes propios de la comisión de aquellos que ingresan por un cambio transitorio. Los administradores cuentan con un panel para gestionar el padrón de estudiantes, el cronograma de actividades, realizar cargas y cancelaciones administrativas de SCT, configurar los parámetros de la cátedra (por ejemplo, la ventana temporal de solicitud/cancelación) y consultar estadísticas y auditoría del sistema.

***b. Perspectiva del producto***

El sistema no depende ni es parte de un proyecto mayor, aunque toma como insumo el padrón de estudiantes exportado desde SIU-Guaraní, se espera este archivo en formato csv, con los campos: nombre, apellido, legajo, email (Todavia no se dispone el formato que se exporta, estos son los campos esperados). La indisponibilidad temporal de estos insumos no impide el funcionamiento general del sistema, aunque puede retrasar la actualización del padrón o del cronograma.

***c. Características de los usuarios***

Se presenta una tabla con las funcionalidades del sistema, señalando con una X el rol de usuario que puede realizarlas:

| Requisito | Acción | Admin. | Docente | Estudiante |
| :---- | :---- | :---: | :---: | :---: |
| **RF01** | Importar padrón de estudiantes desde archivo CSV (SIU-Guaraní) | X | X |   |
| **RF02** | Configurar parámetros y ventanas temporales por cátedra | X | X |   |
| **RF03** | Registrarse (primer ingreso con legajo y contraseña) |   |   | X |
| **RF04** | Iniciar sesión | X | X | X |
| **RF05** | Cerrar sesión | X | X | X |
| **RF06** | Cambiar contraseña | X | X | X |
| **RF07** | Restablecer contraseña | X | X | X |
| **RF08.1 a RF08.4** | Gestionar usuarios (consultar lista, alta, edición y eliminación lógica) | X |   |   |
| **RF09.1 a RF09.3** | Gestionar actividades (registrar, modificar y eliminar) | X | X |   |
| **RF10** | Suspender o cancelar turnos y actividades | X | X |   |
| **RF11** | Consultar actividades y turnos habilitados |   |   | X |
| **RF12** | Solicitar cambio transitorio (SCT) |   |   | X |
| **RF13** | Cancelar SCT propio |   |   | X |
| **RF14** | Consultar SCT activos e historial propio |   |   | X |
| **RF15** | Consultar información de turnos y actividades | X | X |   |
| **RF16** | Exportar listado del día por turno/actividad (CSV) | X | X |   |
| **RF17** | Buscar y consultar padrón de estudiantes | X | X |   |
| **RF18** | Consultar movimientos de un estudiante | X |   |   |
| **RF19** | Cancelar SCT de un estudiante | X | X |   |
| **RF20** | Crear SCT administrativo excepcional (sobrecupo) | X | X |   |
| **RF21** | Baja de estudiante inactivo | X |   |   |
| **RF22** | Asignar docentes a actividades (fijo o rotativo) | X |   |   |
| **RF23** | Crear turnos de recuperación o adicionales restringidos a comisiones | X | X |   |
| **RF24** | Consultar estadísticas de uso del sistema | X |   |   |
| **RF25** | Ver panel de alertas del sistema | X |   |   |
| **RF26** | Registro de auditoría histórica | X |   |   |
| **RF27** | Consultar registro de auditoría histórica | X |  |  |

**3\) Requisitos del Software**

**Requisitos de Interfaz**

***a. Interfaz de Usuario***

La interfaz del sistema debe utilizar los colores institucionales y el logo de la Facultad de Ciencias Médicas (UNLP), evitando alejarse de su identidad visual. El diseño debe ser accesible y completamente operativa tanto desde navegadores de escritorio como celulares, adaptando la distribución de sus componentes de forma responsiva para pantallas de distintos tamaños sin pérdida de funcionalidad ni solapamiento de contenidos.

***b. Interfaces de Software***

**SIU-Guaraní:** importación periódica (no en tiempo real) del padrón oficial de estudiantes inscriptos en la asignatura, a partir de un archivo exportado por el Departamento de Estudiantes de la Facultad de Ciencias Médicas de la Universidad Nacional de La Plata.

**Servidor SMTP:** El sistema se conectará a un servidor SMTP externo para el envío de notificaciones por correo electrónico (envío de contraseña para primer ingreso y restablecimiento de contraseña). La provisión, gestión, mantenimiento y credenciales de acceso del servidor SMTP quedarán exclusivamente a cargo del Área de Sistemas de la Facultad de Medicina.

***c. Interfaces de Hardware***

N/A. El sistema no requiere ni interactúa con interfaces de hardware específicas (periféricos dedicados, sensores o dispositivos de captura externa). El software será desplegado y ejecutado en la infraestructura de servidores web estándar provista por la Facultad de Ciencias Médicas. La institución no establece restricciones en cuanto a lenguajes, frameworks o motores de base de datos a utilizar, otorgando libertad técnica para la definición de la arquitectura de la aplicación 

**Requisitos funcionales**

**RF01 \- Importar padrón de estudiantes desde archivo en formato CSV:** El sistema debe permitir al Docente y al Administrador autenticado cargar un archivo CSV con el formato oficial exportado por SIU-Guaraní correspondiente a una cátedra específica. El sistema debe procesar el archivo, validar su estructura (columnas de legajo, apellido, nombre, correo y comisión asignada) e insertar los registros en la base de datos, informando la cantidad de estudiantes procesados, actualizados y los errores encontrados. Si ya existe un estudiante con el mismo legajo, el sistema actualizará sus datos cuando sea necesario y agregará la cátedra al listado de cátedras en las que el estudiante está inscripto. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF02 \- Configuración de parámetros y ventanas temporales por cátedra:** El sistema debe permitir al Docente autenticado y al Administrador autenticado configurar las políticas de tiempo para la gestión de SCT de su cátedra, incluyendo:

1\. El plazo mínimo de anticipación (en minutos u horas) previo al inicio de una clase para solicitar o cancelar un SCT.

2\. La ventana de apertura de solicitudes (ej. habilitación automática con 7 días de anticipación al inicio de la unidad).

3\. El cupo máximo por defecto asignado a traspasos por comisión.

La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF03 \- Registro de estudiante (Primer ingreso):** El sistema debe permitir a un estudiante no registrado darse de alta ingresando su número de legajo y definiendo una contraseña. El sistema debe validar que el legajo exista previamente en el padrón importado de la cátedra y que no posea una cuenta activa. Tras completar el formulario, el sistema debe enviar un correo electrónico con un enlace de confirmación a la casilla registrada en el padrón para validar la identidad y activar la cuenta. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF04 \- Inicio de sesión:** El sistema debe permitir a los usuarios (estudiante, docente o administrador) iniciar sesión ingresando su identificador (número de legajo para estudiantes, o nombre de usuario/correo para administradores y docentes) y su contraseña. En caso de credenciales inválidas, el sistema debe mostrar un mensaje de error sin especificar cuál de los datos fue erróneo.

**RF05 \- Cierre de sesión:** El sistema debe permitir a cualquier usuario autenticado cerrar su sesión activa desde cualquier pantalla mediante una opción visible, invalidando la sesión y redirigiendo a la pantalla de inicio de sesión.

**RF06 \- Cambio de contraseña:** El sistema debe permitir al usuario autenticado con sesión activa modificar su contraseña actual ingresando la contraseña vigente y la nueva contraseña confirmada. 

**RF07 \- Restablecer contraseña:** El sistema debe permitir al usuario autenticado solicitar el restablecimiento de su clave desde la pantalla de acceso mediante el ingreso de su identificador/correo electrónico, enviando un enlace temporal y seguro a su casilla oficial registrada para crear una nueva contraseña. 

**RF08.1 \- Consultar la lista de usuarios:** El sistema debe permitir al Administrador autenticado consultar la lista de usuarios registrados.

**RF08.2 \- Alta de usuarios:** El sistema debe permitir al Administrador dar de alta nuevos usuarios, seleccionando el rol e ingresando los campos requeridos para cada uno:

**Administrador:** nombre, apellido y correo electrónico.

**Docente:** nombre, apellido, correo electrónico y cátedra.

**Estudiante:** nombre, apellido, correo electrónico, cátedra o cátedras y, para cada cátedra, la comisión correspondiente.

La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF08.3 \- Edición de usuarios:** El sistema debe permitir al Administrador editar los datos de un usuario existente. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF08.4 \- Eliminación de usuario:** El sistema debe permitir al Administrador la eliminación lógica de usuarios. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF9.1 \- Registrar Actividad:** El sistema debe permitir crear una nueva actividad especificando unidad, tipo, comisión, fecha, horario, aula y cupo, quedando esto registrado en el historial de Actividades. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF9.2 \- Eliminar Actividad:** El sistema debe permitir eliminar una actividad existente del cronograma, quedando esto registrado en el historial de Actividades. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF9.3 \- Modificar Actividad:** El sistema debe permitir actualizar cualquiera de los parámetros de una actividad ya registrada, quedando esto registrado en el historial de Actividades. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF10 \- Suspender o cancelar turnos y actividades:** El sistema debe permitir al Docente autenticado y al Administrador autenticado marcar como "Suspendido" o "Cancelado" un turno o una actividad completa (por ejemplo, por paro o problemas edilicios). El sistema debe deshabilitar la solicitud de nuevos SCT hacia ese turno y cancelar automáticamente los cambios transitorios programados hacia allí, notificando el estado en el sistema. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26. Además, aumenta la “Cantidad total de SCT cancelados de forma administrativa” en las estadísticas de uso del sistema.

**RF11 \- Consultar actividades y turnos habilitados:** El sistema debe permitir al estudiante autenticado visualizar el cronograma de actividades, para cada actividad los turnos habilitados para SCT. Por cada turno, el sistema debe mostrar: tipo de actividad, fecha, horario de inicio y fin, aula, comisión y la cantidad de cupos disponibles para cambios transitorios en tiempo real.

**RF12 Solicitar cambio transitorio (SCT):** El sistema debe permitir al estudiante seleccionar una actividad específica y un turno destino diferente al de su cursada habitual para solicitar un cambio transitorio. El sistema debe:

1\. Identificar automáticamente la comisión, fecha y turno de origen del estudiante para esa actividad puntual.

2\. Verificar que la solicitud se realice dentro de la ventana temporal configurada por la cátedra (ej. al menos X minutos u horas antes del inicio del turno) y que la unidad temática se encuentre abierta a cambios.

3\. Verificar que el turno destino disponga de cupo libre para traspasos.

4\. En caso de éxito, registrar la solicitud en estado activo, decrementar en 1 el cupo del turno destino, incrementar en 1 el cupo disponible en el turno de origen, y generar un comprobante digital en pantalla con los datos del traspaso (legajo, nombre, actividad, comisión origen y turno destino).

La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26. Además, aumenta la “Cantidad total de SCT solicitados” en las estadísticas de uso del sistema.

**RF13 \- Cancelar un SCT propio:** El sistema debe permitir al estudiante visualizar sus solicitudes de cambio transitorio en estado activo y solicitar su cancelación. Antes de confirmar la cancelación, el sistema debe validar obligatoriamente que la comisión y turno de origen del estudiante posea al menos un cupo disponible. Si hay cupo, el sistema debe marcar el SCT como "Cancelado", restablecer los cupos respectivos y notificar al estudiante; si la comisión de origen ya completó su capacidad, el sistema debe impedir la cancelación y mostrar un mensaje explicativo informando que no hay vacantes disponibles en su turno original. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.  Además, aumenta la “Cantidad total de SCT cancelados por el estudiante” en las estadísticas de uso del sistema.

**RF14 \- Consultar SCT activos e historial propio:** El sistema debe permitir al estudiante acceder a una sección donde liste:

1\. Sus solicitudes de cambio transitorio activas (mostrando actividad, fecha, horario y comisión destino).

2\. El historial completo de sus solicitudes pasadas con su estado final (Efectivo, Cancelado por el estudiante, Cancelado administrativamente) filtrado por rango de fechas.

**RF15 \- Consultar información de turnos y actividades:** El sistema debe permitir al Docente autenticado y al Administrador autenticado consultar las clases y turnos que tiene asignados. Al seleccionar un turno o fecha, el sistema debe mostrar la actividad correspondiente, el horario, el aula y la cantidad total de estudiantes registrados para esa jornada.

**RF16 \- Exportar listado del día por turno/actividad:** El sistema debe permitir al Docente y al Administrador generar y descargar un listado en formato CSV para una fecha y turno específico con los siguientes datos de los estudiantes: Nombre, Apellido, legajo, si es regular o externo. Dicho reporte debe presentar la nómina completa de asistentes esperados, diferenciando claramente entre:

Estudiantes regulares pertenecientes originalmente a esa comisión.

Estudiantes externos admitidos mediante un cambio transitorio (SCT).

**RF17 \- Buscar y consultar padrón de estudiantes:** El sistema debe permitir al Docente autenticado y al Administrador autenticado buscar estudiantes mediante filtros por fecha, número de legajo, DNI o apellido y nombre, mostrando su información de padrón (datos personales, correo electrónico y comisión asignada).

**RF18 \- Consultar movimientos de un estudiante:** El sistema debe permitir al Administrador consultar el historial cronológico detallado de todos los movimientos de SCT asociados a un estudiante (solicitudes realizadas, turnos de origen y destino, fecha/hora de la transacción y estado del cambio) filtrado por fecha.

**RF19 \- Cancelar SCT de un estudiante:** El sistema debe permitir al Docente autenticado y al Administrador autenticado forzar la cancelación de un SCT activo de un estudiante (por ejemplo, a pedido del estudiante por correo o por regularización). El sistema debe actualizar el estado del SCT a "Cancelado por Administrador", registrar la fecha, hora y usuario responsable, y actualizar los cupos según la disponibilidad de la comisión. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26. Además, aumenta la “Cantidad total de SCT cancelados de forma administrativa” en las estadísticas de uso del sistema.

**RF20 \- Creación de SCT administrativo excepcional (sobrecupo):** El sistema debe permitir al Docente autenticado y al Administrador autenticado registrar un cambio transitorio para un estudiante hacia un turno o comisión destino, omitiendo el control de cupos (permitiendo sobrecupo de forma extraordinaria). El sistema debe registrar la justificación y dejar constancia de que fue un cambio forzado administrativamente. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26. Además, aumenta la “Cantidad total de SCT solicitados” en las estadísticas de uso del sistema.

**RF21 \- Baja de estudiante inactivo:** El sistema debe permitir al Administrador seleccionar o ingresar un estudiante dado de baja de la cátedra y procesar su baja en el sistema, liberando de forma automática sus plazas fijas en su comisión de origen para ampliar los cupos disponibles para SCT. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF22 \- Asignación de docentes a actividades:** El sistema debe permitir al Administrador asociar docentes a unidades temáticas y comisiones específicas, permitiendo definir si dicha asignación es de carácter fijo para todo el período o rotativa por fecha/actividad. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF23 \- Creación de turnos de recuperación o adicionales con restricción de comisión:** El sistema debe permitir al Docente autenticado y al Administrador autenticado dar de alta turnos de recuperación o clases adicionales para una actividad. El formulario debe permitir seleccionar y restringir el acceso exclusivamente a determinadas comisiones afectadas (por ejemplo, comisiones 2, 4 y 50), impidiendo que estudiantes de otras comisiones visualicen o se inscriban a dicho turno. La operación queda asentada en el “Registro de Auditoría” según lo detallado en el RF26.

**RF24 \- Consultar estadísticas de uso del sistema:** El sistema debe permitir al Administrador autenticado acceder a un panel con métricas del período académico, visualizando: 

Cantidad total de SCT solicitados, incluyendo los generados administrativamente (RF20).

Cantidad total de SCT efectivos (Cantidad de SCT solicitadas descontando la Cantidad de SCT canceladas).

Cantidad total de SCT cancelados, discriminando entre cancelaciones realizadas por el estudiante (RF13) y cancelaciones administrativas (RF10 y RF19).

**RF25 \- Panel de alertas del sistema:** El sistema debe proveer al Administrador autenticado una vista con notificaciones y alertas automáticas, tales como: comisiones con cupos al límite, turnos suspendidos con estudiantes afectados pendientes de reubicación y solicitudes fallidas recurrentes.

**RF26 \- Registro de auditoría histórica:** El sistema debe registrar de forma automática e inmutable cada evento y cada cambio de configuración incluido en el siguiente **catálogo** de operaciones auditables:

SCT, requisitos Funcionales referidos: RF10, RF12, RF13, RF19, RF20

Actividades y Turnos, requisitos Funcionales referidos: RF09.1, RF09.2, RF09.3,  RF10, RF22, RF23

Usuarios y padrón, requisitos Funcionales referidos: RF01, RF03, RF08.2, RF08.3, RF08.4, RF21.

Configuración, requisitos Funcionales referidos: RF02.

Cada registro debe almacenar:

Identificador único del evento.

Fecha y hora exacta.

Identificador del usuario que ejecutó la acción, o “Sistema” si fue un proceso automático.

Rol del usuario.

Tipo de operación, según el **catálogo**.

Entidad afectada (SCT, Actividad, Turno, Usuario, Padron, Configuración).

Estado anterior y estado posterior (Opcional).

Los registros sólo pueden crearse: no pueden editarse ni eliminarse desde el sistema, ni siquiera por el Administrador. Nunca se almacenan contraseñas ni credenciales. 

**RF27 \- Consultar registro de auditoría histórica:**  El Administrador autenticado debe poder consultar el “registro de auditoría histórica” filtrando por rango de fechas, usuario, rol, tipo de operación y entidad afectada.

**Requisitos no funcionales**

**RNF01 \- Multiplataforma:** La interfaz web del sistema debe ser accesible y completamente operativa tanto desde navegadores de escritorio como dispositivos móviles.

**RNF02 \- Seguridad:** El sistema validará la identidad de los usuarios mediante legajo y contraseña de forma segura, garantizando el acceso a las funcionalidades según los roles definidos: estudiante, docente y administrador. 

**RNF03 Privacidad:** El sistema restringirá la visualización y consulta de los datos personales de los estudiantes (legajo, nombre, apellido y comisión) exclusivamente a los perfiles con permisos de docentes y administradores.

[Imágenes de firmas omitidas; sus nombres se conservan debajo.]  
Nicolas Agustin Muñoz		Manuel Agustin Haro

[Imagen de firma omitida]  
Reyna Nicolas Joel			Alexis Rodriguez Arteaga

[Imagen de firma omitida]

Santiago Brea                                               Carlos Valverde

*[Imagen de firma omitida]*  
**Germán Galli**

## Anexo B — Esquema SQL de referencia (texto completo de la exportación original)

> Este script es el artefacto original de CasER 4.0 para MySQL. **No ejecutar directamente como migración Django ni asumir que sus relaciones son correctas**; emplear la guía de normalización en la sección 4. Se transcribe para que un agente no necesite archivos externos para revisar entidades, campos y FKs.

```sql
-- Script SQL generado automáticamente por CasER 4.0
-- Base de datos objetivo: MySQL

CREATE DATABASE IF NOT EXISTS `comisionesmecina`;
USE `comisionesmecina`;

CREATE TABLE `cátedras` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_catedra` BIGINT NOT NULL,
  `nombre` VARCHAR(255) NOT NULL,
  `anticipacion_minima_minutos` VARCHAR(255) NOT NULL,
  `dias_apertura_solicitudes` VARCHAR(255) NOT NULL,
  `cupo_maximo_defecto` VARCHAR(255) NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `usuarios` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_usuario` BIGINT NOT NULL,
  `nombre` VARCHAR(255) NOT NULL,
  `apellido` VARCHAR(255) NOT NULL,
  `correo` VARCHAR(255) NOT NULL,
  `legajo` VARCHAR(50) NOT NULL,
  `dni` VARCHAR(50) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `rol` VARCHAR(50) NOT NULL,
  `estado` VARCHAR(50) NOT NULL,
  `fecha_registro` DATE NOT NULL,
  `ultimo_acceso` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE INDEX `uq_usuarios_correo` (`correo`),
  UNIQUE INDEX `uq_usuarios_legajo` (`legajo`),
  UNIQUE INDEX `uq_usuarios_dni` (`dni`)
);

CREATE TABLE `comisiones` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_comision` BIGINT NOT NULL,
  `numero` VARCHAR(50) NOT NULL,
  `id_cátedras` BIGINT NOT NULL,
  `id_asignaciones_docentes` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `unidades` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_unidad` BIGINT NOT NULL,
  `numero` VARCHAR(50) NOT NULL,
  `fecha_inicio` DATE NOT NULL,
  `fecha_fin` DATE NOT NULL,
  `apertura_sct` VARCHAR(255) NOT NULL,
  `cierre_sct` VARCHAR(255) NOT NULL,
  `id_cátedras` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `tipos_de_actividad` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_tipo_actividad` BIGINT NOT NULL,
  `nombre` VARCHAR(255) NOT NULL,
  `descripcion` TEXT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `actividades` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_actividad` BIGINT NOT NULL,
  `descripcion` TEXT NOT NULL,
  `estado` VARCHAR(50) NOT NULL,
  `id_unidades` BIGINT NOT NULL,
  `id_tipos_de_actividad` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `turnos` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_turno` BIGINT NOT NULL,
  `fecha` DATE NOT NULL,
  `hora_inicio` TIME NOT NULL,
  `hora_fin` TIME NOT NULL,
  `aula` VARCHAR(255) NOT NULL,
  `cupo_maximo` VARCHAR(255) NOT NULL,
  `estado` VARCHAR(50) NOT NULL,
  `es_extraordinario` BOOLEAN NOT NULL,
  `comisiones_extraordinarias` VARCHAR(255) NOT NULL,
  `id_actividades` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `sct` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_sct` BIGINT NOT NULL,
  `estado` VARCHAR(50) NOT NULL,
  `fecha_solicitud` DATE NOT NULL,
  `fecha_cancelacion` DATE NOT NULL,
  `tipo_cancelacion` VARCHAR(255) NOT NULL,
  `es_excepcional` BOOLEAN NOT NULL,
  `justificacion` VARCHAR(255) NOT NULL,
  `id_usuarios` BIGINT NOT NULL,
  `id_turnos` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `asignaciones_docentes` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_asignacion` BIGINT NOT NULL,
  `id_usuarios` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `eventos_de_auditoría` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_evento` BIGINT NOT NULL,
  `fecha_hora` DATETIME NOT NULL,
  `rol_usuario` VARCHAR(255) NOT NULL,
  `tipo_operacion` VARCHAR(255) NOT NULL,
  `tipo_entidad` VARCHAR(255) NOT NULL,
  `id_entidad_afectada` BIGINT NOT NULL,
  `estado_anterior` VARCHAR(255) NOT NULL,
  `estado_posterior` VARCHAR(255) NOT NULL,
  `justificacion` VARCHAR(255) NOT NULL,
  `id_usuarios` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `inscripciones` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `id_inscripcion` BIGINT NOT NULL,
  `estado` VARCHAR(50) NOT NULL,
  `fecha_alta` DATE NOT NULL,
  `fecha_baja` DATE NOT NULL,
  `id_usuarios` BIGINT NOT NULL,
  `id_comisiones` BIGINT NOT NULL,
  PRIMARY KEY (`id`)
);

CREATE TABLE `posee` (
  `id` BIGINT NOT NULL,
  `id_cátedras` BIGINT NOT NULL,
  PRIMARY KEY (`id`, `id_cátedras`)
);

-- Restricciones de Claves Foráneas (FOREIGN KEY)
ALTER TABLE `comisiones` ADD CONSTRAINT `fk_comisiones_c_tedras_1` FOREIGN KEY (`id_cátedras`) REFERENCES `cátedras` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `comisiones` ADD CONSTRAINT `fk_comisiones_asignaciones_docentes_2` FOREIGN KEY (`id_asignaciones_docentes`) REFERENCES `asignaciones_docentes` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `unidades` ADD CONSTRAINT `fk_unidades_c_tedras_1` FOREIGN KEY (`id_cátedras`) REFERENCES `cátedras` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `actividades` ADD CONSTRAINT `fk_actividades_unidades_1` FOREIGN KEY (`id_unidades`) REFERENCES `unidades` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `actividades` ADD CONSTRAINT `fk_actividades_tipos_de_actividad_2` FOREIGN KEY (`id_tipos_de_actividad`) REFERENCES `tipos_de_actividad` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `turnos` ADD CONSTRAINT `fk_turnos_actividades_1` FOREIGN KEY (`id_actividades`) REFERENCES `actividades` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `sct` ADD CONSTRAINT `fk_sct_usuarios_1` FOREIGN KEY (`id_usuarios`) REFERENCES `usuarios` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `sct` ADD CONSTRAINT `fk_sct_turnos_2` FOREIGN KEY (`id_turnos`) REFERENCES `turnos` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `asignaciones_docentes` ADD CONSTRAINT `fk_asignaciones_docentes_usuarios_1` FOREIGN KEY (`id_usuarios`) REFERENCES `usuarios` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `eventos_de_auditoría` ADD CONSTRAINT `fk_eventos_de_auditor_a_usuarios_1` FOREIGN KEY (`id_usuarios`) REFERENCES `usuarios` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `inscripciones` ADD CONSTRAINT `fk_inscripciones_usuarios_1` FOREIGN KEY (`id_usuarios`) REFERENCES `usuarios` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `inscripciones` ADD CONSTRAINT `fk_inscripciones_comisiones_2` FOREIGN KEY (`id_comisiones`) REFERENCES `comisiones` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `posee` ADD CONSTRAINT `fk_posee_usuarios_1` FOREIGN KEY (`id`) REFERENCES `usuarios` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE `posee` ADD CONSTRAINT `fk_posee_c_tedras_2` FOREIGN KEY (`id_cátedras`) REFERENCES `cátedras` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
```

## Anexo C — Ambigüedades y límites expresos de la información disponible

- **CSV SIU-Guaraní real:** el SRS indica que todavía no se dispone del formato oficial. En la descripción general espera nombre, apellido, legajo y email; RF01 requiere además comisión asignada. El parser definitivo debe ajustarse al archivo de la institución cuando exista.
- **Políticas de tiempo:** RF02 permite configurarlas pero no fija valores oficiales de anticipación ni de apertura; los ejemplos como «7 días» no son valores obligatorios.
- **Límite total y traspasos:** RF02 menciona «cupo máximo por defecto asignado a traspasos por comisión», RF09 menciona cupo de actividad y RF12 habla de cupos reales por turno. Conservar explícitos ambos conceptos hasta acordar fórmula institucional.
- **Cancelación administrativa sin vacantes:** RF19 dice actualizar cupos «según la disponibilidad»; RF10 cancela SCT por suspensión. El SRS no resuelve exactamente todas las combinaciones de origen lleno, destino suspendido y reubicación. No restituir plazas ficticias; registrar y alertar casos pendientes.
- **SCT «efectivo»:** RF14 usa la categoría histórica «Efectivo», mientras RF24 lo define como total solicitado menos total cancelado; no confundirlo con asistencia confirmada por LUCA (sistema independiente).
- **Correo electrónico:** la sección de interfaces menciona envío de contraseña para primer ingreso, mientras RF03 y RF07 definen enlaces de confirmación y recuperación. Implementar enlaces seguros, sin enviar contraseñas en texto plano.
- **RF07:** dice «usuario autenticado» y «desde pantalla de acceso», una contradicción textual. El flujo seguro de recuperación pre-login responde a su propósito funcional.
- **DNI:** figura como criterio de búsqueda en RF17 y como columna SQL, pero no forma parte de los campos confirmados para importación inicial. No requerirlo para alta por padrón hasta existir dato fiable.
- **Periodización:** SRS habla de cursada anual, unidades temáticas de dos semanas y estadísticas por período académico, pero no prescribe entidad «Período». Si es necesaria para conservar historia, definirla sin atribuirla como requisito explícito.
- **Repositorio:** la estructura, dependencias y estado de implementación en `dev` no pudieron verificarse al generar este archivo. Este documento es autocontenido **en requisitos y esquema de referencia**, no puede afirmar qué código existe o funciona.
- **Documentación institucional:** «Entrevista 1», «Entrevista 2» y «FFB - Sistema de Cambios Transitorios» figuran como referencias del SRS; sus contenidos externos no fueron entregados. No atribuirles reglas adicionales.
