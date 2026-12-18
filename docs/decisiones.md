# Decisiones de modelado

## Compose y PostgreSQL

`compose.production.yaml` es el único Compose productivo. `compose.postgres.test.yaml`
es un entorno auxiliar para pruebas locales sobre PostgreSQL y no debe usarse para
desplegar la aplicación. La producción exige variables de entorno y no publica el
puerto de Django.

La auditoría se protege en la aplicación y mediante triggers: SQLite usa triggers
desde migraciones anteriores y PostgreSQL agrega el trigger
`sct_eventoauditoria_inmutable` en la migración 0012. La cuenta de aplicación no
debe ser superusuario de PostgreSQL.

- Se conserva el usuario de Django porque sus migraciones ya se aplicaron en
  SQLite. PerfilUsuario agrega rol, legajo y correo de padrón sin duplicar
  contraseñas. La futura activación debe usar el correo del perfil y el login de
  Django; aún no se implementaron esos flujos.
- La pertenencia al padrón se representa con Inscripcion por cursada y comisión.
  Se guarda cursada explícitamente para impedir dos inscripciones activas con
  una restricción de base de datos.
- La capacidad física y el límite SCT se guardan por separado. No se persisten
  contadores de lugares. La fórmula, los permisos, el envío de correo, la
  auditoría inmutable y la reserva transaccional pertenecen a fases posteriores.
- Las reglas que comparan relaciones se verifican mediante full_clean en el
  modelo. Los futuros servicios deben invocarlas antes de persistir los cambios.

## Módulo 2 — Estructura académica y cronograma

- Se mantiene la app SCT y la rama de trabajo del usuario. Se comparó la rama
  dev local: no contiene el esquema de modelos ya incorporado en Feature/Nico.
  No se cambió de rama ni se modificaron remotos.
- Administradores de aplicación gestionan la estructura. Los docentes pueden
  editar políticas, unidades, actividades y turnos únicamente en cátedras
  donde tienen una AsignacionDocente. Crear cátedras/cursadas/comisiones y
  modificar el catálogo compartido de tipos queda reservado a administración.
  El superusuario técnico sin perfil SCT no recibe permisos de aplicación.
- Se reutilizan Catedra, Cursada, Comision, Unidad, TipoActividad, Actividad y
  Turno; no hay cambios de esquema ni una nueva migración.
- Aulas se gestionan como el texto del modelo existente. Se rechazan horarios
  superpuestos en una misma aula (sin distinguir mayúsculas), fuera de unidad,
  capacidades inferiores a regulares, y comisiones de otras cursadas.
  No se permiten dos turnos habituales para una misma comisión y actividad.
- TurnoComision distingue pertenencia habitual de elegibilidad de recuperación.
  La recuperación solo se devuelve al alumno cuya comisión está habilitada;
  un vínculo de elegibilidad no agrega asistentes regulares.
- La apertura explícita de unidad prevalece; de lo contrario se calcula
  desde la fecha local de inicio menos los días configurados. Esa misma apertura
  habilita la visualización de la unidad y el inicio de su ventana SCT. Se
  muestran hasta dos unidades abiertas que no hayan terminado, y una unidad
  vencida desaparece al día siguiente de su fecha final. El cierre SCT es el
  mínimo entre cierre explícito de unidad y anticipación al turno. Apertura
  inclusiva, cierre exclusivo. Sin política completa no se indica disponibilidad SCT.
- La consulta de cupos cuenta inscripciones vigentes aunque el alumno todavía
  no haya activado su cuenta; descuenta salidas y suma entradas sin duplicar.
  Se aplica el menor entre plazas físicas y límite SCT restante.
  Este cálculo informa disponibilidad, no reserva plazas.
- Las operaciones registran auditoría en la misma transacción. Ninguna ruta
  nueva permite modificar o borrar eventos. La inmutabilidad integral de la
  bitácora y sus consultas siguen siendo responsabilidad del módulo 5.
- La baja de actividad es lógica. Si existen SCT vinculados se rechaza la
  modificación/baja de los registros académicos que afectarían su historia.
  La suspensión y cancelación de SCT corresponden a RF10, módulo 4; no se
  cambian estados desde estos formularios. Tampoco se traslada un registro
  existente a otro padre académico.
- SQLite permite desarrollar y probar el módulo, pero las garantías de
  concurrencia del motor SCT deben probarse con PostgreSQL. Los bloqueos
  por cátedra están preparados para motores con select_for_update real.
- El cronograma abre desde la raíz. Con DEBUG=True y sin sesión, muestra solo
  los turnos de la cursada ficticia cargada por cargar_demo_academico.
  La vista usa la inscripción de ejemplo en la comisión 1. Para cada actividad
  separa el turno habitual de las alternativas, que pueden corresponder a
  otras comisiones. Los alumnos ficticios no tienen credenciales utilizables
  y el comando conserva los registros existentes. Las fechas son relativas
  al día de carga.

## Módulo 1 — Usuarios, autenticación y padrón

Decisiones confirmadas con el usuario durante esta implementación:

- Se trabaja en `feature/users`, manteniendo `auth.User` + `PerfilUsuario`,
  Django Templates y SQLite. No se altera la migración inicial.
- Una identidad por legajo. El CSV agrega inscripciones en otras cátedras al
  perfil existente. Cátedra y cursada se seleccionan al importar; cada comisión
  debe existir en esa cursada. Un archivo repetido no duplica inscripciones.
- Adaptador provisional UTF-8 con BOM opcional, coma o punto y coma; columnas
  `legajo`, `apellido`, `nombre`, `correo` o `email`, `comision`; `dni` opcional.
  Se admiten columnas adicionales, pero no encabezados repetidos o ambiguos.
  Tamaño inicial máximo 2 MiB y 10.000 filas, configurables.
- Importación parcial: cada fila se procesa en un savepoint. Comisión diferente
  en una inscripción vigente o correo diferente en una cuenta confirmada se
  informa para revisión y revierte la fila completa. No hay una cola persistente
  de revisión; el informe identifica las filas rechazadas para su corrección.
  Las bajas previas no se revierten automáticamente por volver a importar.
- MembresiaDocente habilita la pertenencia a cátedra sin asignación académica.
  Se conserva también el alcance de AsignacionDocente existente. RF22 continúa
  separado; editar una membresía no elimina asignaciones de actividades.
- Alta administrativa con invitación para definir contraseña. Primer ingreso
  de estudiante: legajo + contraseña, envío al correo del padrón, cuenta
  inactiva hasta confirmar por POST. Reenvíos invalidan enlaces anteriores.
- Tokens aleatorios de 256 bits, guardados como SHA-256, finalidad explícita,
  vencimiento y consumo único. Activación: 24 h; recuperación: 1 h. No se
  reactiva una cuenta dada de baja mediante estos enlaces.
- Recuperación anónima y respuesta genérica, igual para identidades desconocidas
  o no habilitadas. Login por legajo de estudiante, usuario o correo del personal.
  Los identificadores ambiguos se rechazan. Los mensajes no distinguen errores
  de usuario y contraseña. Límites persistentes por IP directa e identificador:
  inicialmente 5 peticiones por flujo en 15 minutos, configurables. No se confía
  en X-Forwarded-For. El despliegue deberá configurar el proxy según corresponda.
- Correos en consola, sin SMTP ni credenciales. `SCT_URL_PUBLICA` permite fijar
  el origen de los enlaces; en su ausencia se usa el origen validado por Django.
- El formato del correo se valida con `EmailField`, pero la existencia del buzón
  solo puede conocerse al intentar entregarlo. Las altas y reenvíos confirman
  primero la cuenta/token y luego capturan rechazos SMTP o errores de conexión:
  muestran un aviso accionable y dejan disponible el reenvío, sin responder 500.
- Baja de inscripción separada de desactivación global. Ambas conservan historia;
  las otras cátedras permanecen vigentes ante una baja individual. Se cancelan
  administrativamente SCT activos con origen o destino futuro de las inscripciones
  dadas de baja, sin reingresar al estudiante a un turno: sus plazas regulares
  dejan de contar. Se auditan baja y cancelaciones dentro de la misma transacción.
  La desactivación global elimina las sesiones y anula tokens pendientes.
- La reactivación administrativa revierte la desactivación de la cuenta y queda
  auditada, pero no revierte bajas de inscripción ni restaura sesiones o tokens.
  Si el correo no estaba confirmado, la cuenta continúa inactiva y requiere
  invitación/activación por correo.
- No se permite autodesactivación ni desactivar el último administrador activo.
  La edición conserva el rol; un cambio de rol con historia requiere otro flujo.
  Tampoco cambia el correo confirmado desde este formulario: requiere revisión
  de identidad. Una inscripción no seleccionada al editar no se elimina: se usa
  explícitamente su acción de baja con motivo.
- La eliminación lógica de una cuenta es distinta de la desactivación reversible:
  guarda `PerfilUsuario.eliminado_en`, inhabilita el acceso, conserva datos,
  inscripciones, movimientos y auditoría, y no permite reactivación desde el
  panel. Ambas acciones exigen motivo, están disponibles solo para
  administradores y se confirman en modales separados.
- El correo se mantiene en las cuentas eliminadas para preservar su historial,
  pero la unicidad case-insensitive se aplica únicamente a perfiles con
  `eliminado_en IS NULL`. Las cuentas eliminadas tampoco participan en login,
  recuperación, activación ni búsqueda de identidad.
- La raíz abre el login real. El cronograma y las rutas demo existentes conservan
  su comportamiento de desarrollo; el acceso demo sigue restringido a loopback,
  DEBUG y la bandera correspondiente. La estética institucional se conserva.
- Los eventos se protegen contra edición/borrado en ORM y mediante triggers
  SQLite. La consulta RF27 queda fuera de este módulo. Cambiar de motor exige
  implementar una protección equivalente en esa base.

### Verificación y límites del entorno

- La versión anterior (HEAD, en copia temporal) pasó sus 31 pruebas.
- La suite actual verifica acceso, permisos, CSV, bajas, auditoría y regresiones.
- Se ensayó 0001 → versión actual → 0001 → versión actual en SQLite temporal,
  conservando un perfil sintético previo. No se modificaron datos de producción.
- Docker no fue accesible por permisos del socket. Se usó `.venv` local con
  exactamente `requirements.txt`, sin cambiar dependencias.
- SQLite no prueba la semántica de bloqueos de fila de PostgreSQL. Los servicios
  usan transacciones y bloqueos por cátedra, perfiles, inscripciones y turnos.
  El futuro motor SCT debe compartir el coordinador por cátedra y orden de locks;
  queda pendiente la prueba de concurrencia con una base que soporte locks reales.
- No hay Chrome/Chromium ni herramienta de navegador en este entorno. Se verificó
  el renderizado mediante el cliente Django y el lint de las pantallas nuevas;
  la inspección visual responsive y con teclado en navegador queda pendiente.

## Frontend de usuarios y padrón

A pedido del usuario se migran los formularios y listados de usuarios y padrón
a React y Tailwind, integrados progresivamente en las páginas Django. Se mantienen
las rutas, validaciones y permisos del servidor, los envíos HTML y el respaldo
sin JavaScript. Los recursos compilados se versionan para que Docker continúe
funcionando sin instalar Node; se regeneran con `npm ci` y `npm run build`.



# Decisiones del módulo 4 — Operaciones docentes

Cada decisión indica el problema, lo que se resolvió provisoriamente y qué RF o pruebas alcanza.
Las marcadas **Pendiente de confirmar** dependen de otro módulo o de la cátedra.

## D1. Alcance del docente en la consulta de turnos (RF15, RF16)
- **Problema:** `catedras_visibles()` le da al docente toda la cátedra apenas tiene una asignación, pero RF15 habla de los turnos que *tiene asignados*.
- **Decisión:** `turnos_del_docente()` filtra por `AsignacionDocente`. Una asignación **fija** abarca los turnos habituales de su comisión y unidad. Una **rotativa** abarca solo el turno indicado. El administrador ve todo su alcance.
- **Efecto:** un docente que pide un turno ajeno recibe 404, igual que si no existiera (evita IDOR).
- **Pruebas:** `AlcanceTests`, `VistasTests`.

## D2. Turnos de recuperación en el listado esperado (RF16)
- **Problema:** no existe un modelo de inscripción a recuperaciones.
- **Decisión:** en una recuperación solo se listan como esperados los alumnos que ingresan por SCT. Los regulares quedan vacíos.
- **Pendiente de confirmar:** cómo se anotan los alumnos a una recuperación (módulos 2 y 3).
- **Pruebas:** `test_recuperacion_lista_solo_entradas_por_sct`.

## D3. SCT con `reubicacion_pendiente`
- **Problema:** `cupos()` cuenta ese SCT como salida del origen y no como entrada al destino.
- **Decisión:** el listado usa la misma lógica. El alumno no aparece en ningún turno hasta que se resuelva la reubicación.
- **Pendiente de confirmar:** con el módulo 3, que define cuándo se activa ese estado.
  Resuelto por D16: solo con origen operativo y sin vacante.
- **Pruebas:** `test_reubicacion_pendiente_no_aparece_en_ningun_listado`.

## D4. Estado "Efectivo"
- **Decisión:** este módulo no cambia el estado de ningún SCT. Los estados `activo` y `efectivo` se tratan igual en el listado esperado.
- **Pendiente de confirmar:** cuándo un SCT pasa a efectivo. No se debe inferir asistencia: LUCA es un sistema independiente.

## D5. Formato del CSV (RF16)
- **Problema:** con coma como separador, Excel en configuración regional es-AR muestra todo en una sola columna.
- **Decisión:** separador `;`, codificación UTF-8 con BOM y columnas `Nombre;Apellido;Legajo;Condición`. El SRS solo pide "formato CSV".
- **Seguridad:** las celdas que empiezan con `=`, `+`, `-`, `@`, tabulación o retorno de carro se prefijan con `'`.
- **Pruebas:** `test_csv_usa_punto_y_coma`, `test_csv_neutraliza_formulas`, `test_exportar_descarga_csv_con_bom`.

## D6. Validación de asignaciones (RF22)
- **Reglas:** solo el administrador asigna. El docente debe existir, estar activo y tener membresía en la cátedra de la comisión. La modalidad fija no lleva turno y la rotativa lo exige. No se permiten duplicados. Cada alta queda auditada con el código `RF22` en la misma transacción.
- **Pendiente de confirmar:** hoy estas reglas están solo en el servicio. Falta una migración con las restricciones en la base. El modelo `AsignacionDocente` es del módulo 2.
- **Pruebas:** `AsignacionTests`.

## D7. Operaciones que modifican SCT (RF10, RF19, RF20)
- **Decisión:** este módulo no escribe sobre `CambioTransitorio` ni sobre los cupos. Cuando exista `services/cambios.py` se llamará a:
  - `cancelar_sct_administrativo(actor, sct, motivo)`
  - `crear_sct_excepcional(actor, inscripcion, turno_destino, justificacion)`
  - `suspender_turno_y_cancelar_sct(actor, turno, estado, motivo)`
- **Pendiente de confirmar:** las firmas con el módulo 3.

## D8. Auditoría
- **Decisión:** se usa `registrar()` de `services/usuarios.py` con los códigos
  `RF22`, `RF10`, `RF19` y `RF20`, ya implementados por los módulos 3 y 4.
- **Efecto:** el módulo 5 los incluye en `ACCIONES` (D25), así que la consulta
  los muestra con nombre descriptivo en lugar del código.

# Decisiones del módulo 5 — Auditoría, movimientos y panel

## D9. Escritor de auditoría para código nuevo (RF26)
- **Problema:** existen dos funciones de escritura, `registrar()` en
  `services/usuarios.py` y `auditar()` en `services/academico.py`.
- **Decisión:** no se modifican. El código nuevo de los módulos 3 y 4 usa
  `registrar()`. `auditar()` queda para las operaciones académicas, que
  siempre tienen un usuario con perfil.
- **Motivo:** evitar cambios en módulos ajenos y conflictos con sus ramas.
- **Efecto:** `auditar()` no debe usarse en procesos automáticos: falla si
  `actor` es `None`. Las cancelaciones automáticas de RF10 usan `registrar()`.
- **Pendiente de confirmar:** evaluar la unificación cuando el módulo 3 esté
  estabilizado.

## D10. Códigos de auditoría y eventos históricos (RF26, RF27)
- **Decisión:** los códigos nuevos se guardan con la numeración del SRS
  (`RF02`, `RF09.1`–`RF09.3`, `RF10`, `RF12`, `RF13`, `RF19`, `RF20`). Los
  eventos históricos con códigos genéricos (`alta_academica`,
  `edicion_academica`, `baja_actividad`) no se reescriben ni se reinterpretan:
  conservan su descripción actual.
- **Motivo:** la bitácora es inmutable y no se actualizan filas existentes;
  además, las descripciones existentes fueron definidas por otros módulos.
- **Efecto:** `ACCIONES` solo recibe claves nuevas, sin modificar las
  existentes. La entidad se muestra con un nombre legible (`perfilusuario` →
  “Usuario”) y el filtro por entidad usa esos nombres.

## D11. Acceso a movimientos por alumno (RF18)
- **Decisión:** página propia en `/padron/<pk>/movimientos/`, no modal, con
  filtro por rango de fechas y paginación. Enlace “Movimientos” por fila del
  padrón, visible solo para administradores.
- **Motivo:** RF18 exige filtrado por fecha; una página es enlazable, paginable
  y funciona sin JavaScript.
- **Efecto:** cambio mínimo en el módulo 1: URL por fila en `views/usuarios.py`,
  enlace en `FilaPadron` de `frontend/usuarios/index.jsx`, regeneración del
  bundle y actualización del parámetro de caché en `usuarios/base.html`.

## D12. Alcance de RF26 en esta etapa
- **Estado:** la infraestructura está completa (modelo, inmutabilidad, consulta,
  catálogo). Los módulos 3 y 4 cubren RF10, RF12, RF13, RF19 y RF20; el módulo 2
  emite RF02 y RF09.1–RF09.3 (D32).
- **Efecto:** RF26 queda cubierto para las operaciones del catálogo que hoy
  existen y RF27 puede cerrarse.

## D13. Leyenda de las tablas (RF18, RF25, RF27)
- **Problema:** el `<caption>` se mostraba como texto suelto ("630 eventos"),
  sin alineación con las columnas ni jerarquía visual, dentro de un contenedor
  con borde y encabezado.
- **Decisión:** una sola clase compartida, `tabla-con-leyenda`, aplicada a las
  tablas de auditoría, movimientos, estadísticas y alertas. Concentra el estilo
  de la leyenda en un selector en lugar de ir sumando nombres de tabla.
- **Motivo:** las cuatro tablas pertenecen al módulo 5; el padrón y el portal
  docente siguen siendo de los módulos 1 y 4 y conservan su aspecto actual.
- **Efecto:** si el equipo decide unificar el resto, alcanza con agregar la
  clase a esas tablas y subir el `?v=` de `usuarios.css`. Es CSS escrito a mano:
  no requiere recompilar el bundle. Las clases `tabla-auditoria` y
  `tabla-movimientos` se conservan porque identifican el contenido en las
  pruebas.

## D14. Umbrales de alertas de cupo (RF25)
- **Problema:** RF25 pide alertas de "cupos al límite" sin definir el umbral.
- **Decisión:** los umbrales se guardan en **plazas libres**, no en porcentaje,
  con dos niveles (advertencia y crítica) y un interruptor por alerta. Una sola
  fila global (`ConfiguracionAlertas`, `pk=1`) para todas las cátedras, creada
  con valores por defecto en la primera consulta. Valores iniciales:
  advertencia 2, crítica 1, horizonte 14 días.
- **Motivo:** en un turno de 30 lugares, 5% y 2% colapsan a 1 y 0 plazas; el
  porcentaje solo cambia el resultado en turnos grandes y depende de cada aula.
  "Avisame cuando quede 1 lugar" es lo que el administrador puede accionar.
  Al ser configurable, el valor exacto deja de ser una decisión irreversible.
- **Alcance de cada alerta:**
  - **Cupo físico:** `plazas` libres del turno (capacidad menos ocupación
    esperada), según `cupos()` de `services/academico.py`.
  - **Lugares para SCT:** `disponible` del mismo cálculo (`min(plazas,
    limite_sct - entradas)`). Solo se evalúa si hay límite configurado en el
    turno o en la cátedra; sin límite, la alerta sería un duplicado de la física.
  - Ambas pueden dispararse en el mismo turno y se muestran juntas, con el
    nivel más grave.
- **Alcance temporal:** solo turnos y actividades habilitados, con inicio entre
  ahora y el horizonte configurado. Turnos pasados, suspendidos o cancelados no
  generan alerta.
- **Efecto:** el panel vive en `/alertas/` y la configuración en
  `/alertas/configuracion/`, ambas exclusivas de administración. No modifica
  modelos ni servicios de otros módulos: solo consume `cupos()`.
- **Rendimiento:** el panel recalcula los cupos con `cupos()` turno por turno,
  para no duplicar la fórmula del módulo 2. Con 54 turnos en el horizonte son
  unas 165 consultas: aceptable para una pantalla de administración. Si el
  volumen crece, se optimiza con una consulta agregada que replique `cupos()`.
- **Pendiente de confirmar:** la auditoría de los cambios de esta configuración
  se resolvió después con D19 (`RF25_configuracion`).

## D15. Solicitudes fallidas recurrentes (RF25)
- **Problema:** "solicitudes fallidas recurrentes" no tiene definición en el
  SRS y el sistema no registraba los rechazos.
- **Decisión:** modelo `IntentoFallidoSCT` (alumno, actividad, turno destino
  opcional, cátedra, motivo y fecha) más una ventana configurable. Valores por
  defecto: **3 rechazos del mismo alumno sobre la misma actividad en 24 horas**.
- **Motivo:** "3 en total" no es recurrencia; la ventana evita alertas eternas.
- **Efecto en el módulo 3 (contrato):** cada vez que un servicio de cambios
  rechace una solicitud, debe crear un `IntentoFallidoSCT` con el motivo
  correspondiente (`sin_cupo`, `fuera_de_ventana`, `turno_suspendido`,
  `sin_inscripcion`, `sct_activo`, `turno_no_habilitado`, `otro`).
- **Trampa importante:** el registro debe escribirse **fuera** del
  `transaction.atomic()` que se revierte. Si se crea dentro del bloque que
  termina en error, el rollback lo borra y la alerta nunca aparece.
- **Efecto:** el panel muestra los casos recurrentes. El módulo 3 ya escribe en
  el modelo (`services/cambios.py`) fuera de la transacción revertida (D22).

## D16. Reubicación pendiente en las alertas (RF25, RF10, RF19)
- **Decisión:** la alerta se calcula con `CambioTransitorio.reubicacion_pendiente
  = True`; no requiere columnas ni tablas nuevas.
- **Contrato con los módulos 3 y 4:** el flag se activa **solo** cuando el turno
  de origen sigue operativo (turno y actividad habilitados) pero no tiene lugar
  para recibir al estudiante. Si el origen está suspendido o cancelado no hay
  plaza a la que volver: el caso se resuelve con una recuperación (RF23) y no se
  marca pendiente. Si se activa en toda cancelación administrativa, la alerta
  sobre-reporta y deja de ser útil.
- **Efecto:** la vista agrupa los casos de suspensión de turno (RF10) y de
  cancelación administrativa sin vacante (RF19), con una fila por estudiante
  afectado. Muestra estudiante, actividad, turno de origen, turno de destino,
  motivo y fecha. El destino se rotula "Turno de destino" y no "Turno
  suspendido" porque una cancelación de RF19 puede dejar pendiente un destino
  que sigue habilitado; su estado real se muestra en la celda.

## D17. Métricas de RF24 y el estado "efectivo"
- **Problema:** RF24 define "SCT efectivos" como solicitados menos cancelados,
  mientras RF14 usa "Efectivo" como estado histórico. Nada asigna hoy ese
  estado.
- **Decisión:** `efectivos` cuenta solo los SCT no cancelados cuyo turno de
  destino ya terminó (`fin <= ahora`); la fecha se comprueba incluso si el
  estado guardado es `efectivo` (D33). `solicitados` y los cancelados se
  informan aparte. `efectivos_registrados` y `activos_vencidos` quedan como
  señales de calidad de datos.
- **Motivo:** un SCT con turno futuro todavía no ocurrió; contarlo como efectivo
  confunde "solicitado" con "efectivo". No se infiere asistencia ni se equipara
  actividad pasada con efectividad; LUCA es externo e independiente.
- **Efecto:** no hay migración. Un SCT activo aparece como activo hasta que su
  turno termina; recién entonces suma a efectivos. No se elimina el estado del
  modelo.

## D18. Solicitud fallida no es evento de auditoría (RF25, RF26)
- **Decisión:** los rechazos se guardan en `IntentoFallidoSCT` y no en
  `EventoAuditoria`.
- **Motivo:** el catálogo de RF26 es cerrado y una solicitud rechazada no es una
  operación auditable; además ensuciaría la bitácora y podría exponer datos
  personales innecesarios.
- **Efecto:** `/auditoria/` no muestra rechazos; `/alertas/` sí los resume.

## D19. Auditoría del cambio de configuración de alertas (RF25, RF26)
- **Problema:** el catálogo de RF26 sólo incluye RF02 dentro de
  "Configuración". La configuración de umbrales de alertas no está listada.
- **Decisión:** se audita igual, con el código nuevo `RF25_configuracion`
  ("Configuración de alertas") y la entidad `configuracionalertas`. Es una
  extensión deliberada del catálogo, pedida por el equipo: si un administrador
  deja los umbrales en valores que silencian las alertas, queda el rastro.
- **Cómo se registra:** la vista toma la fila única con `select_for_update()`
  dentro de `transaction.atomic()`, guarda la instantánea de los once campos
  antes y después, y llama a `registrar()` con la misma transacción. Un
  formulario inválido no genera evento.
- **Qué no se guarda:** datos personales, sesiones ni credenciales. Sólo
  umbrales, interruptores y horizonte.
- **Efecto:** el cambio es global (una sola fila para todo el sistema), así que
  el evento alcanza para saber quién modificó qué y cuándo. Si dos
  administradores guardan a la vez, gana el último y la bitácora conserva
  ambos eventos; no hay control optimista con conflicto visible.

## D20. Presentación del panel de alertas (RF25)
- **Problema:** tres tablas apiladas se leían como un bloque continuo y los
  interruptores de la configuración quedaban en una línea aparte de su
  etiqueta.
- **Decisión:** cada bloque es un `<details>` con un `<summary>` que muestra el
  título, la cantidad de casos y la peor gravedad; se abre sólo el primer bloque
  con casos. Sin JavaScript: el acordeón es nativo y navegable por teclado. Los
  interruptores se muestran en la misma línea que su etiqueta, con el check al
  final.
- **Motivo:** reduce el ruido visual sin ocultar información de forma
  permanente, y mantiene el estado abierto/cerrado en el propio HTML.
- **Efecto:** el panel sigue mostrando los tres bloques en el orden cupo,
  reubicación e intentos.
- **Fuera de alcance por ahora:** ordenamiento por columnas y aviso de alertas
  fuera del panel (badge en el menú). Se evalúan después de la primera entrega.
  El ordenamiento en servidor es de costo bajo, pero ordenar sólo la página
  visible en el cliente daría resultados falsos si más adelante se pagina.

## D25. Catálogo de auditoría para códigos de otros módulos (RF26, RF27)
- **Problema:** los módulos 1 y 2 emiten códigos (`crear_catedra`,
  `editar_catedra`, `eliminar_catedra`, `RF08.4_reactivacion`,
  `reenvio_activacion`) que no estaban en `ACCIONES`; RF27 los mostraba como
  código crudo.
- **Decisión:** se agregan solo claves nuevas al diccionario, sin renombrar ni
  reinterpretar las existentes (D10). No se modifica código de los módulos 1
  ni 2: el cambio vive en `views/auditoria.py`.
- **Efecto:** las filas nuevas muestran una descripción legible; las entidades
  ya estaban cubiertas (`catedra`, `perfilusuario`). El catálogo deja de
  depender de que cada módulo recuerde avisar su código.
- **Pruebas:** `test_catalogo_cubre_codigos_de_otros_modulos`,
  `test_acciones_nuevas_tienen_descripcion`.

## D26. Activos vigentes y turnos ya realizados en RF24 (RF24, D17, D23)
- **Problema:** el panel sumaba en `activos` todos los SCT no cancelados,
  incluidos los de turnos ya pasados, y el aviso pedía "marcarlos como
  efectivos", una acción que ningún módulo ejecuta.
- **Decisión:** `activos` cuenta solo los vigentes
  (`turno_destino__fin > ahora`). `con_turno_realizado` es el mismo valor que
  `efectivos` (D33): no cancelados con turno terminado. Se retira del panel el
  aviso de marcarlos como efectivos.
- **Motivo:** alinear la métrica con D23 (efectivo derivado en consulta) y con
  D33, sin inferir asistencia.
- **Efecto:** un SCT vencido ya no infla "activos"; se informa como efectivo.
  No hay migración ni cambio de modelo.
- **Pruebas:** `test_panel_muestra_metricas_y_estado_derivado`,
  `test_resumen_calcula_las_metricas_de_rf24`.

## D27. Rango de fechas inválido en estadísticas (RF24)
- **Problema:** un filtro inválido podía dejar la vista sin métricas
  coherentes o mostrar totales en cero como si fueran reales.
- **Decisión:** si el formulario no valida, la vista usa `resumen_vacio()` y
  no consulta filas; el panel informa el error del formulario.
- **Efecto:** nunca se muestran métricas de un rango imposible (por ejemplo,
  `desde > hasta`). Sin cambios de modelo.
- **Pruebas:** `test_rango_invalido_no_muestra_metricas`.

## D28. Estado visible en los movimientos de RF18 (RF18, D23)
- **Problema:** la consulta mostraba el estado persistido, así que un SCT
  activo con turno pasado seguía apareciendo como "Activo".
- **Decisión:** cada fila usa `estado_visible()` de `services/cambios.py` para
  mostrar "Efectivo" cuando corresponde, sin escribir en la base.
- **Motivo:** una sola definición de efectividad para RF14 y RF18 (D23).
- **Efecto:** la página es de solo lectura; no toca el motor de cambios.
- **Pruebas:** `test_activo_con_turno_pasado_se_muestra_efectivo`.

## D29. Comisiones afectadas en la alerta de cupo (RF25)
- **Problema:** la alerta de cupo nombraba el turno pero no decía qué
  comisiones cursan en él, dato necesario para decidir a quién avisar.
- **Decisión:** el panel muestra "Comisiones 1, 2…" con las comisiones del
  turno, tomadas de la relación ya existente.
- **Efecto:** solo presentación; no cambia el cálculo ni los umbrales.
- **Pruebas:** `test_panel_de_cupo_muestra_comisiones_afectadas`.

## D30. Detalle de eventos en la auditoría (RF26, RF27)
- **Problema:** la tabla sólo mostraba el estado anterior/posterior como JSON
  volcado, difícil de leer, y la columna de cátedra consumía ancho.
- **Decisión:** la fila principal conserva ID, fecha y hora, usuario, rol,
  acción y entidad; se agrega una columna "Ver detalle". Al abrirla aparece
  una fila con `ID Entidad`, `Cátedra` (cuando existe), y dos bloques
  **Estado anterior** / **Estado actual** con sólo los campos que cambiaron,
  más la justificación. Sin diferencias se muestra "No hay cambios."
- **Motivo:** leer un cambio puntual es más útil que inspeccionar JSON; la
  cátedra no está en el SRS pero se conserva como dato de contexto; el ID
  técnico de la entidad deja de ocupar la tabla.
- **Cómo se implementa:** `_cambios()` en `views/auditoria.py` devuelve dos
  listas de pares campo/valor; `detalle-auditoria.js` alterna la fila con
  `aria-expanded` y `aria-controls`. El marcado base no depende de JavaScript.
- **Efecto:** sin cambios de modelo ni migración. Los booleanos se muestran
  como Sí/No y los valores ausentes como `—`.
- **Pruebas:** `test_detalle_muestra_campos_cambiados_y_justificacion`,
  `test_cambios_sin_diferencias_quedan_vacios`.

## D31. Filtros nativos y paginación compartida (RF27, RF18, RF24, RF25)
- **Decisión:** "Tipo de acción" usa un `<select>` nativo, igual que "Rol" y
  "Entidad afectada"; se elimina el selector de radios y su JavaScript. La
  paginación agrega **Primera** y **Última** además de Anterior/Siguiente.
- **Motivo:** unificar la interacción del formulario y permitir saltar al
  extremo sin recorrer página por página.
- **Nota de revisión cruzada:** Primera/Última se implementó en
  `templates/usuarios/paginacion.html`, que comparten los módulos 1 y 4. El
  cambio es sólo presentación y no altera parámetros; esos módulos deberían
  revisarlo antes del PR conjunto.
- **Efecto:** todas las pantallas paginadas del sistema heredan los botones.
- **Pruebas:** `test_filtro_de_accion_es_un_select`,
  `test_paginacion_ofrece_primera_y_ultima`.

# Decisiones del módulo 3 — Motor de SCT y portal del estudiante

## D21. Cupos, bloqueos y concurrencia (RF12, RF13)
- **Decisión:** `services/cambios.py` no persiste contadores; calcula disponibilidad
  con `cupos()` de `services/academico.py` y bloquea ambos turnos involucrados
  (`bloquear_turnos`, ordenado por `pk`) junto con los `CambioTransitorio`
  activos de la actividad antes de validar y guardar.
- **Límite del entorno:** la suite actual (`SCT/tests_cambios.py`) corre sobre
  SQLite y verifica el rechazo del segundo pedido en secuencia; la prueba de
  concurrencia simultánea real con locks de fila queda pendiente sobre PostgreSQL.

## D22. Rechazos de solicitud e intentos fallidos (RF12, RF25)
- **Decisión:** toda validación de negocio fallida en `_solicitar()` levanta
  `SolicitudRechazada` (subclase de `ValidationError`) para revertir la
  transacción principal y registrar `IntentoFallidoSCT` fuera del
  `transaction.atomic()` (según contrato D15). Si el turno no pertenece al
  alcance visible del estudiante (otra cátedra, unidad no liberada o recuperación
  no autorizada), se oculta con `Turno.DoesNotExist` (404) y no se registra intento.

## D23. Estado "Efectivo" derivado en consulta (RF14)
- **Decisión:** `estado_visible()` y `mis_cambios()` consideran `"Efectivo"` todo
  cambio en estado `activo` cuyo `turno_destino.fin <= timezone.now()`, sin
  requerir un job que mute filas históricas (alineado con D17 y `estadisticas.py`).

## D24. Convivencia con `services/sct_admin.py` (módulo 4)
- **Decisión:** los servicios del módulo 4 conservan sus firmas, pero reutilizan
  las utilidades del módulo 3 en lugar de duplicarlas: `bloquear_turnos`,
  `turno_origen`, `origen_con_lugar` y `origen_operativo` viven en
  `services/cambios.py` y `sct_admin.py` las importa. No hay import circular.

# Decisiones del módulo 2 — Emisión de auditoría académica

## D32. RF02 y RF09.x en la auditoría (RF02, RF09.1–RF09.3, RF26)
- **Problema:** el módulo 2 auditaba con códigos genéricos
  (`alta_academica`, `edicion_academica`, `baja_actividad`) y agrupaba en
  `editar_catedra` tanto la identidad de la materia como sus parámetros de SCT.
  RF02 no se emitía nunca.
- **Decisión:** las altas y ediciones de `Actividad` emiten `RF09.1` y `RF09.3`;
  la baja lógica de actividad emite `RF09.2`. Los turnos habituales conservan
  `alta_academica`/`edicion_academica` y los de recuperación siguen en `RF23`.
- **RF02:** `_auditar_catedra()` compara solo los campos de política
  (`anticipacion_minutos`, `dias_apertura`, `limite_sct_por_defecto`). Si cambian,
  emite `RF02`; si cambian `nombre` o `codigo`, emite `editar_catedra`. Una
  edición puede generar ambos eventos. El alta emite solo `crear_catedra`.
- **Por qué el turno no pasa a RF09.x:** el turno habitual conserva el código que
  ya emitía para no reescribir la semántica histórica ni ampliar el alcance del
  cambio. RF09.1 queda asociado a `Actividad`, que es la entidad que el SRS
  denomina actividad. Es una decisión provisional del equipo.
- **Efecto:** los eventos nuevos usan los códigos del catálogo y el filtro de
  RF27 los muestra con su descripción. Los eventos históricos no se reescriben
  (D10) y no hay migración.
- **Pruebas:** `test_politica_se_guarda_y_audita`,
  `test_editar_solo_identidad_no_emite_rf02`,
  `test_editar_identidad_y_politica_emite_dos_eventos`,
  `test_crear_catedra_no_emite_rf02`,
  `test_turno_habitual_conserva_codigo_generico`, y las pruebas RF09 de
  `tests_materias.py`.

## D33. SCT efectivos exige turno realizado (RF24, D17, D26)
- **Problema:** `efectivos = solicitados - cancelados` contaba como efectivo un
  SCT activo cuyo turno todavía no había ocurrido, así que aparecía a la vez
  como solicitado y como efectivo.
- **Decisión:** `efectivos` cuenta los SCT no cancelados (`activo` o `efectivo`)
  cuyo `turno_destino.fin` ya pasó. La comprobación por fecha se aplica también
  al estado `efectivo` persistido. Los cancelados nunca suman, aunque su turno
  haya pasado. Un turno en curso no cuenta hasta que termina.
- **Motivo:** "Efectivo" describe una clase que ya ocurrió. La fórmula literal
  de RF24 mezclaba solicitudes futuras con efectivas; la cátedra confirmó que un
  SCT futuro no debe figurar como efectivo. No implica asistencia: LUCA sigue
  siendo externo e independiente.
- **Efecto:** el panel separa solicitados, activos (turno futuro), efectivos
  (turno terminado) y cancelados. `por_cursada()` aplica la misma regla. No hay
  migración ni cambio de modelo.
- **Pruebas:** `test_un_sct_con_turno_futuro_no_cuenta_como_efectivo`,
  `test_el_estado_efectivo_tambien_comprueba_la_fecha`,
  `test_resumen_calcula_las_metricas_de_rf24`.

## D34. Asignación de docentes por filas (RF22)
- **Problema:** el formulario mostraba juntas las comisiones, unidades y turnos de todas las
  materias; al crecer el catálogo era difícil encontrar cada una.
- **Decisión:** el docente se elige una vez y las asignaciones se cargan en filas
  `materia → comisión → unidad (+ modalidad y turno)`. El botón **+** agrega filas. En cada
  fila el navegador solo ofrece las comisiones, unidades y turnos de la materia elegida; el
  servidor valida lo mismo (no se confía en el filtro del navegador).
- **Modalidades:** *fija* = toda la unidad, sin turno. *rotativa* = un turno puntual,
  obligatorio. Tres clases sueltas son tres filas rotativas. El turno se filtra por unidad y
  por comisión habilitada.
- **Atomicidad:** `asignar_docente_por_filas()` guarda todas las filas o ninguna; el error
  indica la fila (`Fila N: ...`). Reutiliza `asignar_docentes()`, así que las reglas y la
  auditoría (RF22) no cambian. Se pierde elegir varias comisiones/unidades de una vez;
  se compensa con filas.
- **Pruebas:** `test_formulario_asigna_varias_filas`, `test_una_fila_invalida_no_guarda_ninguna`,
  `test_pantalla_filtra_comisiones_unidades_y_turnos_por_materia` y afines en `tests_docentes.py`.

## D35. Políticas SCT opcionales por unidad
- **Problema:** las fechas absolutas de apertura/cierre en el alta de unidad no expresaban las
  reglas de negocio que ya configura la cátedra: días de anticipación para mostrar/habilitar la
  unidad y minutos antes de clase para pedir/cancelar un SCT.
- **Decisión:** cada unidad puede definir opcionalmente esos dos valores como cantidades numéricas.
  Si quedan vacíos, hereda la política de su cátedra. Los campos antiguos de fecha absoluta se
  conservan para no descartar configuraciones guardadas antes de este cambio; los nuevos valores
  numéricos tienen prioridad cuando se informan.
- **Efecto:** visualización, solicitud y cancelación usan la política efectiva de la unidad. No se
  requiere completar fechas de apertura/cierre al crear unidades nuevas.
- **Pruebas:** `test_formulario_unidad_ofrece_limites_opcionales_heredables_de_catedra` y
  `test_politica_opcional_de_unidad_sobrescribe_la_de_catedra`.

## D36. Los minutos de anticipación solo limitan la cancelación de un SCT
- **Problema:** RF02 describe un plazo mínimo de anticipación para solicitar o cancelar, pero la
  cátedra pidió que ese parámetro se use únicamente para cancelar un SCT propio.
- **Decisión:** la ventana de solicitud abre con los días de apertura de la unidad y cierra al
  inicio del turno (o antes si la unidad define `cierre_sct`). El plazo de minutos ya no interviene
  en la solicitud; solo se aplica al cancelar un SCT (RF13) y en la indicación de la pantalla.
- **Efecto:** una cátedra puede configurar una anticipación alta sin bloquear nuevas solicitudes.
  Las etiquetas de cátedra y unidad ahora dicen "para cancelar un SCT".
- **Pruebas:** `test_la_anticipacion_no_limita_la_solicitud`, `test_fuera_de_plazo`,
  `test_puede_cancelar_depende_del_plazo`.

## D37. Ajustes de interfaz y gestión de alumnos por docentes
- **Problema:** en varios formularios la opción vacía decía "Seleccioná ...", la cátedra de una
  comisión se mostraba como "Cátedra" aunque el campo representa una cursada, y un docente no
  podía dar de alta alumnas/os desde el padrón de su cátedra.
- **Decisión:** los desplegables obligatorios usan un único placeholder "Seleccionar una opción";
  los filtros conservan etiquetas descriptivas. El campo `cursada` se rotula "Cursada". Las
  comisiones de un turno se limitan a la cursada de su actividad (además de la cátedra).
  Un docente autenticado puede crear cuentas de rol alumno únicamente con comisiones de sus
  cátedras visibles; editar cuentas y crear personal siguen siendo exclusivos del administrador.
- **Motivo:** RF08.2 reserva el alta de personal al administrador, pero en la operación diaria el
  docente del padrón necesita incorporar alumnos de su cátedra. La restricción por cátedra y rol
  mantiene el alcance de permisos sin habilitar la gestión de cuentas ajenas.
- **Efecto:** `CuentaForm` recibe el actor para acotar cátedras y comisiones; `guardar_cuenta` y
  `invitar_cuenta` validan que el docente solo opere sobre alumnos inscriptos en sus cátedras.
  Los docentes no ven "Crear tipo de actividad" fuera del alta de actividades y los turnos de
  recuperación muestran una etiqueta visual propia.
- **Pruebas:** `tests_usuarios.py` (alta de alumno por docente, rechazo de comisión ajena y de
  alta de personal) y `tests_docentes.py` (enlace de tipo de actividad solo al crear).

## D38. Filtros encadenados en turnos y actividades
- **Problema:** en el filtro de turnos, al elegir una cátedra el desplegable de unidades seguía
  mostrando unidades de otras cátedras, y el de tipos todas las actividades del sistema.
- **Decisión:** las opciones se acotan en cadena: cátedra → unidades de esa cátedra → tipos de
  actividad con actividades en la cátedra o unidad elegida. Al cambiar una selección se limpia
  la siguiente si deja de corresponder. El servidor también acota las unidades al responder un
  GET con cátedra seleccionada.
- **Motivo:** evita combinaciones inválidas y reduce opciones irrelevantes; no se confía solo
  en el filtro del navegador para la relación cátedra–unidad.
- **Efecto:** `FiltroTurnosForm` usa `SelectConDatos` y expone `data-catedra` en unidades y
  `data-catedras`/`data-unidades` en tipos; `filtros-turnos.js` aplica la cascada en el cliente.
- **Pruebas:** `tests_docentes.py::test_filtro_de_unidades_y_tipos_se_acota_por_catedra`.

## D39. Acceso a crear tipo de actividad también desde Crear Turno/Actividad
- **Problema:** al quitar la tarjeta de tipo de actividad de la pantalla "Crear Turno/Actividad"
  se perdió un acceso directo que el equipo usa al cargar el cronograma.
- **Decisión:** se restaura la tarjeta "Tipo de actividad" en la pantalla de creación guiada
  (`docente_turnos_crear`), manteniendo el enlace dentro del alta de actividades y sin volver a
  mostrarlo en los formularios de unidades o turnos.
- **Efecto:** el enlace vuelve a aparecer con la cátedra preseleccionada; no cambian permisos ni
  flujos de auditoría.
- **Pruebas:** `tests_docentes.py::test_filtro_de_catedra_y_creacion_requieren_catedra_concreta`.

## D40. Ajuste del selector de cátedras móvil del estudiante
- **Problema:** el texto del botón del menú de cátedras recortaba los descendentes de letras
  como la "g" por tener `line-height: 1`, y la flecha lateral no resultaba cómoda en móvil.
- **Decisión:** se aumenta el interlineado del botón y de su texto, se conserva el truncado con
  elipsis para nombres largos y se elimina la flecha decorativa del botón.
- **Pruebas:** `tests_acceso_demo.py::test_materias_y_turnos_se_limitan_a_la_inscripcion_del_alumno`.

## D41. Edición y eliminación de turnos desde el listado
- **Problema:** editar un turno podía cambiar las comisiones dejando sin correspondencia a
  estudiantes ya esperados, y eliminarlo podía quitar del cronograma un turno habitual con
  estudiantes inscriptos.
- **Decisión:** docentes y administradores gestionan turnos desde el listado, siempre dentro de
  sus cátedras visibles. La edición y la baja rechazan turnos pasados/en curso, actividades o
  cursadas canceladas y cualquier turno referenciado por un SCT en cualquier estado, para
  preservar sus relaciones e historial. Al eliminar, también se exige que no haya alumnos
  regulares esperados ni asignaciones docentes rotativas. En turnos habituales con regulares,
  se permiten cambios de horario/aula/capacidad compatibles, pero no reemplazar sus comisiones.
  La reprogramación debe seguir siendo futura y no puede quitar una comisión ligada a una
  asignación docente rotativa.
  Las recuperaciones no cuentan alumnos regulares; sus vínculos se conservan como
  `habilitadas`. La baja solo se confirma por POST y registra una auditoría con la instantánea
  del turno eliminado. Los mensajes de resultado aparecen en el listado.
- **Motivo:** no hay un estado de baja lógica de Turno y sus relaciones usan `PROTECT`; bloquear
  los casos con asistentes o referencias es preferible a borrar historia o alterar la nómina
  esperada de forma silenciosa.
- **Pruebas:** `tests_academico.py::AcademicoTests` cubre acceso/resultado, SCT por estado,
  asistentes regulares, recuperaciones, asignaciones, turnos pasados y actividades canceladas.

## D42. Filtros y confirmación de cambios excepcionales
- **Problema:** el selector de turnos para RF20 mezcla cursadas y unidades, y el botón de
  confirmación compartido usaba el tono destructivo aun para altas.
- **Decisión:** agregar filtros opcionales de cursada, unidad y fecha que actualizan el listado
  al cambiar la selección; el POST solo acepta turnos que correspondan a esos filtros. La búsqueda
  de estudiante devuelve opciones del alcance autorizado y requiere seleccionar un resultado.
  Registrar un cambio excepcional abre el modal con acción primaria. El modal compartido también
  usa primario por defecto; los formularios destructivos declaran tono de peligro explícitamente.
  Los botones de volver usan la variante secundaria delineada. Los formularios de usuarios
  transfieren al modal el tono semántico según la acción, también en el frontend React.
- **Efecto:** los filtros y la búsqueda se limitan al alcance activo del docente/administrador.
  La pantalla de cambio excepcional usa ancho amplio; los filtros se apilan verticalmente,
  centrados y con un ancho común amplio, y el turno de destino queda inmediatamente debajo en el
  mismo bloque visual para que el flujo sea intuitivo.
- **Pruebas:** `tests_sct_admin.py::VistasSctAdminTests` valida filtros y confirmación de RF20;
  `tests_materias.py::DesactivarCursadaTests` verifica el tono destructivo de la desactivación;
  `tests_usuarios.py` comprueba tonos primario y peligro en formularios React.

## D43. Cambio de estado desde edición de turnos
- **Problema:** el formulario de edición de turno no exponía el estado del cronograma, aunque
  suspender o cancelar un turno requiere cancelar SCT activos y dejar auditoría.
- **Decisión:** ofrecer el cambio de estado en la edición de turnos existentes y en las pantallas
  de suspensión, con botones separados **Suspender** (naranja) y **Cancelar** (rojo), cada uno
  con su propio modal de confirmación y tono. El motivo se ingresa en un campo aparte y la
  transición usa el servicio de suspensión/cancelación; los nuevos turnos siguen iniciándose
  habilitados. No se permite reactivar ni combinar una transición de estado con otros cambios.
- **Efecto:** el estado y las cancelaciones de SCT se registran en una transacción; si falla la
  transición, no se modifica el turno. El formulario de edición ya no envía el estado, por lo que
  guardar datos comunes no lo altera. La confirmación compartida permite tono primario, naranja
  o rojo por botón. La edición muestra actividad y día de cursada como contexto y distribuye los
  campos en dos columnas en pantallas anchas. Los formularios de creación y edición de recursos
  académicos (unidades, actividades, turnos, recuperaciones y tipos de actividad) usan el mismo
  ancho amplio; los campos se organizan en un bloque centrado de dos por fila (el impar queda
  centrado), con la etiqueta arriba del control y espaciado uniforme; comisiones ocupa toda la fila.
