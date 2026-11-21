# Decisiones de modelado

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
  desde la fecha local de inicio menos los días configurados. El cierre es el
  mínimo entre cierre de unidad y anticipación al turno. Apertura inclusiva,
  cierre exclusivo. Sin política completa no se indica disponibilidad SCT.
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
- Baja de inscripción separada de desactivación global. Ambas conservan historia;
  las otras cátedras permanecen vigentes ante una baja individual. Se cancelan
  administrativamente SCT activos con origen o destino futuro de las inscripciones
  dadas de baja, sin reingresar al estudiante a un turno: sus plazas regulares
  dejan de contar. Se auditan baja y cancelaciones dentro de la misma transacción.
  La desactivación global elimina las sesiones y anula tokens pendientes.
- No se permite autodesactivación ni desactivar el último administrador activo.
  La edición conserva el rol; un cambio de rol con historia requiere otro flujo.
  Tampoco cambia el correo confirmado desde este formulario: requiere revisión
  de identidad. Una inscripción no seleccionada al editar no se elimina: se usa
  explícitamente su acción de baja con motivo.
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
