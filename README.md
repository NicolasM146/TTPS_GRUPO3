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

## Módulo 2: estructura académica y cronograma

Abrir http://localhost:8000/ para ver el cronograma. En desarrollo se puede
recorrer el ejemplo sin una cuenta. Las pantallas de esta rama son el ingreso
de prueba y el cronograma del estudiante.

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
