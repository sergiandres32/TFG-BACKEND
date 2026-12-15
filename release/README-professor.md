# Jutge Runtime Release for Professor

## Actualización de CRAAX a v0.6.4

La configuración anterior de `0.6.0-demo` publicaba API `18000`, panel docente `18501`, panel de alumnado `18502` y portal de asignaturas `18503`. El ejemplo `release/professor.env.example` conserva estos puertos mediante variables. Los valores reales de CRAAX, el proxy y el nombre del proyecto Compose deben verificarse en el servidor: el repositorio no demuestra cuál es la configuración actualmente desplegada.

**No ejecutar `make db-reset-seed`, `make db-clean`, `docker-compose down -v` ni eliminar volúmenes durante una actualización:** pueden borrar asignaturas, ejercicios, entregas y otros datos.

### Antes de actualizar

1. Identificar con el equipo administrador la versión instalada, el nombre de proyecto Compose, los contenedores y el volumen PostgreSQL realmente usados. Los nombres fijos de contenedor de 0.6.0 se eliminaron después; no hay que deducir el volumen por el nombre del contenedor. Confirmar los puertos y las rutas del proxy existentes.
2. Hacer y verificar una copia restaurable de la base y conservar la configuración actual en un lugar seguro. Identificar si ya hay ejercicios SIOP antes de importar otros; no sembrar ni reimportar a ciegas.
3. Coordinar con quien administra CRAAX el procedimiento de actualización y recuperación. Esta guía no puede determinar desde aquí cómo reutilizar el volumen existente ni qué credenciales están activas.
4. Preparar `.env.professor` **sin sobrescribir una configuración existente**. Usar `release/professor.env.example` como referencia: define los puertos 18xxx, `JUDGE_EXECUTION_IMAGE=jutge-runtime:v0.6.4`, `POSTGRES_PASSWORD`, `JWT_SECRET`, `LTI_BOOTSTRAP_CONSUMER_KEY`, `LTI_BOOTSTRAP_CONSUMER_SECRET` y las URL LTI. Para SOFIA, acordar y configurar también `JUTGE_SERVICE_API_KEYS` por un canal seguro; si está vacía, la API de servicio queda desactivada. No subir secretos a Git.
5. Si se conserva la base, `POSTGRES_PASSWORD` debe corresponder a la contraseña ya configurada en PostgreSQL, o cambiarse mediante un procedimiento coordinado dentro de PostgreSQL. Cambiar solo el fichero de entorno **no** actualiza la contraseña almacenada. Verificar que la credencial utilizada en la URL de base de datos sea compatible con su formato.
6. Confirmar la URL HTTPS, las rutas y cabeceras del proxy y las credenciales LTI con Atenea. Ngrok no es necesario si CRAAX dispone de una vía HTTPS adecuada. Los valores `http://YOUR_HOST` del ejemplo son marcadores, no URLs seguras listas para producción. Revisar también el firewall: los puertos de API y paneles pueden quedar expuestos en todas las interfaces; el ejemplo limita PostgreSQL a loopback.

### Arranque y validación controlados

La imagen `jutge-runtime:v0.6.4` se construye localmente, no se descarga de un registro. El perfil usa `make stack-up-professor`, pero **no ejecutar ese comando hasta verificar el nombre Compose, el volumen y la configuración del servidor**: una ejecución desde otro directorio o con otro proyecto puede crear una base distinta o recrear servicios. Si el servidor usa un nombre de proyecto explícito, preservarlo mediante la configuración acordada con el administrador.

Una vez actualizado de forma coordinada, comprobar: estado y logs de API, worker y PostgreSQL; existencia de los ejercicios anteriores; acceso docente y alumno desde Atenea; una entrega C y su resultado; y, con Hugo, autenticación de la API de servicio y un envío completo desde SOFIA. No enviar claves ni código de alumnado por canales públicos. HTTPS, paneles LTI y SOFIA real siguen pendientes de validación en CRAAX.

## Ports

The normal development stack keeps the ngrok-compatible host ports `8000`, `8501`, `8502` and `8503`. The professor release uses `.env.professor` to publish the same services on `18000`, `18501`, `18502` and `18503` without editing the Compose file. PostgreSQL stays on the internal Compose network; the sample maps it to a random loopback-only port for optional local administration, avoiding conflicts with existing host databases.

## Start the release

1. Copy `release/professor.env.example` to `.env.professor`.
2. Set `YOUR_HOST` to a hostname reachable from Atenea and configure `POSTGRES_PASSWORD`, `JWT_SECRET` and LTI consumer credentials in `.env.professor`. Set `JUTGE_SERVICE_API_KEYS` if SOFIA uses the service API. Use independent, randomly generated secrets and do not commit them.
3. Build and start the stack with `make stack-up-professor`.
4. Check the API at `http://YOUR_HOST:18000/docs`; the teacher and student panels use ports `18501` and `18502`.

Do not place production secrets in the example file or commit the local `.env.professor`. Configure HTTPS and a trusted proxy before exposing the service. When upgrading an existing PostgreSQL volume, changing `POSTGRES_PASSWORD` in the environment does not change the stored database password; coordinate a backup and password migration before starting the updated services.

## Submission isolation

The API persists a job and the worker launches a separate, disposable Docker container for that job. The execution container has a read-only root filesystem, a bounded executable `/tmp`, no network, dropped Linux capabilities, no-new-privileges, a PID limit, and configurable memory/CPU quotas. Submission contents are sent to the runner through a length-framed stdin payload; the execution container receives no host bind mounts or Docker socket. A Docker launch failure fails the job instead of falling back to local execution.

Default quotas are 512 MiB RAM, one CPU and 64 processes. They can be changed in `.env.professor` if the course workload requires different limits.

## Verify the sandbox

After the image is built, run the integration test inside the worker container:

```bash
docker-compose -f docker-compose-api.yml exec worker python3 dev-tools/test_worker_docker_sandbox.py
```

The test checks ordinary C execution, exercise/test arguments, a ZIP/Makefile project with a teacher fixture overriding a project file, an intentional memory-limit hit, and a successful job after that hit. It uses a temporary SQLite database and leaves the application database unchanged.

## Release packaging and synchronization

`release/build_release_dir.sh v0.6.4` and `release/build_release.sh v0.6.4` refuse to overwrite existing outputs and copy only paths from `release/release_manifest_runtime.txt`. Build releases from the intended Git commit, not from a working tree with unrelated changes. The example image tag `jutge-runtime:v0.6.4` is built locally by Compose; it is not a published registry image.