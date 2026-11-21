# Arquitectura actual

`config/` contiene configuración y rutas generales. La app existente `SCT/`
contiene el código de dominio. Sus modelos se agrupan en usuarios, académico,
cambios y auditoría. Django usa SQLite local con Docker como entorno del equipo.

`SCT/views/academico.py` conecta el cronograma con las plantillas en
`SCT/templates/cronograma/`. El ingreso de prueba usa `SCT/templates/login/`.
Ambos heredan de `SCT/templates/layout.html`, que incluye la barra
institucional y toma de `SCT/templates/base.html` la estructura HTML.
El layout del estudiante carga los estilos y agrega el panel de materias.

Las validaciones de gestión quedan en `SCT/forms/academico.py` y los servicios
de permisos, escritura y auditoría en `SCT/services/academico.py`, disponibles
para conectar a futuras pantallas de gestión. En esta rama se retiraron las
rutas y plantillas de esa interfaz.

La ruta inicial abre el cronograma. Con una sesión iniciada, el módulo usa
el perfil de SCT que provea el módulo 1. En desarrollo hay una vista de
lectura con inscripciones ficticias para probar las recuperaciones por
comisión. La creación de solicitudes corresponde al módulo 3.

## Acceso y padrón

- `services/autenticacion.py`: backend de credenciales, límites persistentes,
  emisión/consumo de tokens y recuperación. El correo se envía tras el commit.
- `services/usuarios.py`: cuentas, membresías docentes y bajas transaccionales;
  preserva inscripciones e historial de SCT y elimina sesiones al desactivar.
- `services/padron.py`: adaptador CSV provisional e importación con savepoints
  por fila, además de consulta filtrada por alcance de cátedra.
- `forms/usuarios.py`, `views/usuarios.py` y `templates/usuarios/`: formularios,
  rutas y pantallas de acceso/gestión usando el layout institucional existente.
- `crear_admin_sct`: bootstrap por consola, sin convertir automáticamente al
  superusuario técnico en administrador de aplicación.
- `0002`: añade membresías, finalidad de token, baja lógica y límites de intentos.
  `0003`: añade triggers de inmutabilidad de auditoría en SQLite.

Las pantallas de usuarios integran componentes React y Material UI en `frontend/usuarios/`.
Django entrega datos de los formularios y tablas mediante `json_script`, conserva
el HTML como respaldo y recibe los mismos formularios GET/POST con CSRF. Tailwind
compila los estilos a `SCT/static/SCT/dist/`; los recursos compilados se versionan
para mantener el arranque con Docker sin dependencia de Node en el contenedor.
# Botones compartidos

Las plantillas Django y los componentes React usan `SCT/static/SCT/css/botones.css`.
La clase `boton` se combina con `boton--primario`, `boton--secundario`,
`boton--inverso` (sobre fondos oscuros), `boton--peligro` o `boton--icono`. Los enlaces que
representan acciones de navegación pueden usar las mismas clases. Los estilos
de ubicación y tamaño particulares permanecen en la pantalla correspondiente.

