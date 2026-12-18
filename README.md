# HTTPS_GRUPO3

Proyecto Django SCT para desarrollo con Docker. Python y las dependencias se instalan
en la imagen; cada integrante solo necesita Docker con soporte para contenedores
Linux y Docker Compose.

La app de la web está en `SCT/`:

- `models/`: modelos de datos. Importar cada modelo en `models/__init__.py`.
- `views/`: vistas y lógica de las páginas.
- `forms/`: formularios.
- `templates/SCT/`: plantillas HTML, con `base.html` para reutilizar.
- `static/SCT/`: estilos (`css/`), scripts (`js/`) e imágenes (`img/`).
- `migrations/`: migraciones generadas por Django.
- `management/commands/`: comandos personalizados.
- `urls.py`: rutas de la app, ya conectadas al proyecto.

La configuración del proyecto está en `config/` y `manage.py` está en la raíz.

## Iniciar el proyecto

La primera vez, desde esta carpeta y con Docker Desktop funcionando:

```sh
docker compose build
docker compose run --rm web python manage.py migrate
docker compose up
```

`build` descarga la imagen de Python e instala las dependencias dentro de Docker.
`migrate` crea o actualiza las tablas de la base de datos y `up` inicia el proyecto.

Después, para trabajar normalmente, alcanza con `docker compose up`.
Si cambian las dependencias o el `Dockerfile`, usar `docker compose up --build`.
Si hay nuevas migraciones, volver a ejecutar el comando `migrate`.
Docker reutiliza lo descargado; no hace falta instalar Python ni Django en la compu.

Abrir http://localhost:8000. Los cambios del código se reflejan automáticamente
porque la carpeta está montada dentro del contenedor.

## Comandos útiles

```sh
docker compose run --rm web python manage.py check
docker compose run --rm web python manage.py createsuperuser
docker compose down
```

Para agregar dependencias, declararlas en `requirements.txt` y ejecutar
`docker compose up --build`. La versión de Python está fijada en el `Dockerfile`.
SQLite guarda los datos en `db.sqlite3`, que no se sube a Git.

Opcionalmente, copiar `.env.example` a `.env` para personalizar la configuracion.
Docker Compose carga ese archivo. La clave predeterminada es solo para desarrollo.

Esta configuración usa el servidor de desarrollo de Django.

### Probar PostgreSQL con Docker

El Compose base conserva SQLite para desarrollo. Para probar la aplicación con
PostgreSQL, completar en `.env` las variables `POSTGRES_DB`, `POSTGRES_USER` y
`POSTGRES_PASSWORD`, y ejecutar el Compose de pruebas:

```sh
docker compose -f compose.postgres.test.yaml up --build -d
docker compose -f compose.postgres.test.yaml run --rm web python manage.py migrate
docker compose -f compose.postgres.test.yaml run --rm web python manage.py check
```

El servicio `db` guarda los datos en el volumen `postgres_data`. El entorno no
carga datos de prueba automáticamente. Para detener los contenedores sin borrar
la base, usar `docker compose -f compose.postgres.test.yaml down`.

Para una ejecución productiva se usa exclusivamente `compose.production.yaml`.
Copiar `.env.production.example` como
`.env.production`, completar sus valores fuera de Git y ejecutar:

```sh
docker compose --env-file .env.production -f compose.production.yaml up --build -d
```

El Compose productivo no monta el código fuente ni publica el puerto hacia
Internet. El proxy HTTPS debe reenviar las solicitudes al puerto interno 8000.

## Módulo 2: estructura académica y cronograma

Abrir http://localhost:8000/cronograma/ para ver el cronograma de desarrollo. En desarrollo se puede
recorrer el ejemplo sin una cuenta. Las pantallas de esta rama son el ingreso
de prueba y el cronograma del estudiante; el módulo 1 incorpora el acceso real y la gestión.

Para probar con datos ficticios, con Docker funcionando:

```sh
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py cargar_demo_academico
docker compose up --build
```

El ejemplo muestra a un estudiante de **Comisión 1**. Usá **Comisión de
destino** para filtrar los turnos alternativos de las comisiones 2 a 8. Cada
actividad conserva visible el turno habitual y las recuperaciones autorizadas.
El comando agrega los ejemplos faltantes cuando ya existe la cátedra ficticia.

El cronograma muestra las dos unidades habilitadas más recientes de la
materia. La primera unidad está visible desde el inicio y cada unidad
siguiente aparece el mismo día en que termina la anterior. **Comisión de
destino** filtra las alternativas de las unidades visibles.

### Probar dos sesiones de estudiante

En PowerShell, con Django instalado localmente, ejecutar estos comandos
desde la raíz y usar http://127.0.0.1:8000/cronograma/.

```powershell
$env:SCT_ACCESO_DEMO = "1"
python manage.py cargar_demo_academico --con-acceso
python manage.py runserver 127.0.0.1:8000
```

Ingresá con `90000001` y elegí Fisiología o Histología en **Mis materias**.
En Fisiología cursás en la Comisión 1 y en Histología, en la Comisión 3.
Usá **Cerrar sesión** en la barra y entrá con `90000002` para ver Fisiología
con la Comisión 2.
Este acceso funciona con `DEBUG=True` desde el equipo local y reconoce
únicamente las dos cuentas ficticias.

La baja conserva el historial. Los cambios con SCT vinculados se coordinan
con el módulo de cambios; la solicitud/cancelación SCT no es parte del módulo 2.
Las fechas de la demo se calculan respecto del día de carga.

Validaciones del módulo:

```sh
docker compose run --rm web python manage.py test SCT
docker compose run --rm web python manage.py makemigrations --check --dry-run
```

## Módulo 1: usuarios, autenticación y padrón

La raíz `/` abre el inicio de sesión real. Antes de usarlo, aplicar migraciones:

```sh
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py crear_admin_sct --correo tu-correo@dominio.edu --nombre TuNombre --apellido TuApellido
```

El correo con el enlace para definir contraseña aparece en la consola del comando.
Abrilo y confirmá la contraseña para activar al primer administrador SCT.
El comando permite reenviar la invitación del mismo primer administrador si aún
está pendiente; una vez activado, los siguientes se crean desde **Usuarios**.
`createsuperuser` por sí solo no concede el rol administrador SCT.

Después de iniciar sesión, el administrador puede crear docentes, administradores
y estudiantes, editar sus datos, consultar el padrón, importar un CSV y dar bajas.
Los docentes pueden importar y consultar el padrón de sus cátedras autorizadas.
Se ingresa con legajo o correo registrado. La contraseña debe tener al menos 7 caracteres.
**Primer ingreso** envía la confirmación al correo del padrón. **Olvidé mi
contraseña** permite recuperar el acceso; **Cambiar contraseña** exige la actual.

Para importar, deben existir la cátedra, su período y sus comisiones (gestión
académica). Seleccionar la cátedra y cargar un `.csv` UTF-8 de hasta 2 MiB:

```csv
legajo,apellido,nombre,email,comision
10001/1,Pérez,Ana,ana@dominio.edu,1
```

Se admite `correo` en lugar de `email`, columna `dni` opcional, BOM y punto y
coma como separador. Este formato es provisional hasta contar con un export
oficial de SIU-Guaraní. Los datos del ejemplo son sintéticos.

Reimportar no duplica alumnos ni inscripciones. Si el legajo ya existe y se
importa otra cátedra, se agrega la inscripción al mismo alumno. Los conflictos
se informan por fila sin sobrescribir comisiones vigentes o correos confirmados.
Los filtros de fecha del padrón corresponden a la fecha de alta de inscripción.

La baja de una inscripción conserva la cuenta y sus otras cátedras. La
desactivación de cuenta afecta todas sus inscripciones e invalida las sesiones.
Ambas acciones piden motivo, conservan historia y cancelan los SCT futuros
activos afectados. No se permite autodesactivación del administrador.

Por defecto, los mensajes de correo se imprimen en consola. Para probar con
Resend, copiá `.env.example` como `.env` en la raíz (junto a `compose.yaml`),
poné tu API key en `RESEND_API_KEY` y dejá `SCT_EMAIL_TEST_MODE=True`. En ese
modo todos los correos de activación y recuperación se redirigen a
`delivered@resend.dev` y usan `onboarding@resend.dev`, sin enviar a destinatarios
reales ni requerir un dominio propio. Revisá el mensaje en Emails en el panel de
Resend. Para envíos reales, desactivá el modo de prueba y verificá un dominio.
`SCT_URL_PUBLICA` fija la URL de los enlaces. Si ejecutás Python localmente,
exportá las variables: Django no lee `.env` por sí solo. Docker Compose lee `.env`
y pasa las variables declaradas en `compose.yaml` al contenedor.

También se puede verificar localmente sin Docker:

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test SCT
```

Las migraciones preservan el esquema inicial. SQLite protege la auditoría con
triggers contra edición/borrado; no habilita pruebas de locks reales del motor
SCT. La consulta de auditoría RF27 corresponde a otro módulo.

### Frontend de usuarios y padrón

Las pantallas de usuarios usan React, Material UI y Tailwind integrados en Django. Las rutas,
la autorización, los formularios y las validaciones siguen en Django. Se conserva
HTML de respaldo para cuando JavaScript no está disponible. Los archivos
compilados de `SCT/static/SCT/dist/` se incluyen en el repositorio, por lo que
Docker no necesita instalar Node para ejecutar el proyecto.

Para modificar los componentes en `frontend/usuarios/`, instalá Node y ejecutá:

```sh
npm ci
npm run build
```

Incluí los archivos compilados actualizados junto con los cambios de código.

### Datos sintéticos para pruebas locales

Para poblar una base de desarrollo con una muestra más amplia:

```sh
.venv/bin/python manage.py migrate
.venv/bin/python manage.py cargar_datos_prueba
```

Con Docker Compose, usar `docker compose run --rm web python manage.py cargar_datos_prueba`
después de aplicar las migraciones. El comando requiere `DEBUG=True`, agrega datos
ficticios sin borrar ni actualizar registros existentes y se puede repetir sin
crear duplicados. Si un identificador reservado ya pertenece a otra cuenta o
cátedra, cancela la operación. Usar solo en una base de desarrollo: las cuentas
de ejemplo tienen una contraseña pública y el comando agrega eventos de auditoría.

Crea tres cátedras identificadas como datos de prueba, cinco comisiones por
cátedra, 120 estudiantes, tres docentes, un administrador, 360 inscripciones y
90 turnos. Los legajos usan el formato `25853/6` y cada estudiante queda
inscripto en las tres cátedras, cuyos nombres son Fisiología, Histología y
Biofísica. Las fechas de los cronogramas se fijan
al crear los registros; repetir el comando conserva las fechas existentes.

Para ingresar a la aplicación:

- Administrador: `sct_prueba_admin@example.com`.
- Docente: `sct_prueba_docente1@example.com`.
- Estudiante: legajo `25801/6`.
- Contraseña compartida de prueba: `SCT-Demo-2026!`.

Los correos terminan en `example.com` y no se envían invitaciones. La carga no
registra asistencia ni crea cambios transitorios: esas funciones dependen de los
flujos implementados por sus módulos.

También se crean accesos rápidos para desarrollo: `admin@example.com`,
`docente@example.com` y el legajo `1234`, todos con contraseña `1234`.
Estas cuentas son únicamente para pruebas locales.
