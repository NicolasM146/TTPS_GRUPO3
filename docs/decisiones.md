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
