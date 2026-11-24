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
- **Decisión:** se usa `registrar()` de `services/usuarios.py` con los códigos `RF22` (implementado) y `RF10`, `RF19`, `RF20` (a implementar).
- **Pendiente de confirmar:** que el módulo 5 los agregue al diccionario `ACCIONES` de `views/auditoria.py`, para mostrar nombres descriptivos en lugar del código.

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
  (`RF12`, `RF13`, `RF10`, `RF19`, `RF20`). Los eventos históricos con códigos
  genéricos (`alta_academica`, `edicion_academica`, `baja_actividad`) no se
  reescriben ni se reinterpretan: conservan su descripción actual.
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
- **Estado:** la infraestructura está completa (modelo, inmutabilidad,
  consulta, catálogo). La cobertura de RF10, RF12, RF13, RF19 y RF20 queda
  pendiente de los módulos 3 y 4.
- **Efecto:** RF27 puede cerrarse; RF26 no se declara completo hasta que
  existan esos servicios.

## D13. Leyenda de las tablas de movimientos y auditoría (RF18, RF27)
- **Problema:** el `<caption>` se mostraba como texto suelto ("630 eventos"),
  sin alineación con las columnas ni jerarquía visual, dentro de un contenedor
  con borde y encabezado.
- **Decisión:** se estiliza solo en las tablas del módulo, con las clases
  `tabla-movimientos` y `tabla-auditoria`. El padrón y el portal docente
  conservan su aspecto actual.
- **Motivo:** esas tablas pertenecen a los módulos 1 y 4; unificarlas requiere
  su revisión.
- **Efecto:** si el equipo decide unificar, alcanza con promover la regla a
  `.gestion caption` y subir el `?v=` de `usuarios.css`. Es CSS escrito a mano:
  no requiere recompilar el bundle.