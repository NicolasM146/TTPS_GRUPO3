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
