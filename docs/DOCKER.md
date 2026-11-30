# Docker: Ejecución Aislada

Uso de Docker para ejecutar programas de estudiantes de forma segura con límites de recursos.

## Por qué Docker

- **Aislamiento**: El código del estudiante no afecta al sistema
- **Límites de recursos**: Evita que consume infinito CPU/memoria
- **Reproducibilidad**: Entorno consistente para todas las evaluaciones
- **Seguridad**: No hay acceso a la red ni sistema de archivos del host

## Requisitos

Instalar Docker:
- **Windows/Mac**: [Docker Desktop](https://www.docker.com/products/docker-desktop)
- **Linux**: `sudo apt install docker.io` (Debian/Ubuntu)

Verificar:
```bash
docker --version
```

## Uso

### 0. Levantar stack completo (API + worker + Streamlit)

```bash
make stack-up
```

Servicios expuestos:

- API: http://localhost:8000/docs
- Streamlit admin: http://localhost:8501
- Streamlit student: http://localhost:8502
- Streamlit subjects: http://localhost:8503

Parar todo:

```bash
make stack-down
```

Para el despliegue de profesor, usa `make stack-up-professor` con `.env.professor`. Ese perfil publica API/UI en `18000` y `18501-18503`; el perfil normal mantiene `8000` y `8501-8503` para las pruebas ngrok.

### Evaluación enviada desde la API

Los envíos de `/submissions` los procesa el worker. En producción, el worker lanza un contenedor Docker efímero por job; no ejecuta el código del alumno en su propio contenedor ni llama al runner CLI `run_in_docker.py`.

El contenedor del job usa la misma imagen construida para API/worker y recibe el payload por stdin, sin bind mounts. Por defecto aplica:

- 512 MiB de memoria y swap limitada al mismo tamaño.
- 1 CPU y un máximo de 64 procesos.
- Red deshabilitada, root filesystem de solo lectura y tmpfs `/tmp` acotado.
- Capacidades descartadas, `no-new-privileges` y UID/GID sin privilegios.
- Eliminación al terminar. Si Docker falla, el worker falla cerrado y no ejecuta localmente.

Los límites se pueden ajustar con `JUDGE_DOCKER_MEMORY`, `JUDGE_DOCKER_CPUS`, `JUDGE_DOCKER_PIDS_LIMIT` y `JUDGE_DOCKER_JOB_TIMEOUT`.

### 1. Construir imagen

Primera vez (o si cambias el Dockerfile):
```bash
docker build -t jutge:latest .
```

### 2. Ejecutar evaluación

```bash
python3 run_in_docker.py submissions/estudiante1_sort_words.c test_cases/sort_words/tests.json
```

Con límites personalizados:
```bash
python3 run_in_docker.py submissions/estudiante1_sort_words.c test_cases/sort_words/tests.json \
  --memory 256m \
  --cpus 0.5
```

Con reconstrucción automática:
```bash
python3 run_in_docker.py submissions/estudiante1_sort_words.c test_cases/sort_words/tests.json \
  --build
```

### 3. Resultado

El output es idéntico al de ejecución directa:
```json
{
  "results": [...],
  "summary": {"passed": 2, "failed": 0}
}
```

## Parámetros de run_in_docker.py

| Parámetro | Default | Descripción |
|---|---|---|
| `--memory` | 512m | Límite de memoria (256m, 512m, 1g, 2g) |
| `--cpus` | 1 | CPUs asignadas (0.5, 1, 2) |
| `--build` | - | Reconstruir imagen antes de ejecutar |

## Ejemplos de límites

```bash
# Estudiante novato: recursos bajos
python3 run_in_docker.py submission.c tests.json --memory 256m --cpus 0.5

# Programa normal
python3 run_in_docker.py submission.c tests.json --memory 512m --cpus 1

# Programa complejo
python3 run_in_docker.py submission.c tests.json --memory 1g --cpus 2
```

## Seguridad

El contenedor:
- No tiene acceso a la red (`--network=none`)
- No puede acceder a archivos del host (excepto entrada/salida con `:ro`)
- Está limitado en memoria y CPU
- Se elimina automáticamente tras la ejecución

## Debugging

### Ver logs de Docker
```bash
# Últimos contenedores ejecutados
docker ps -a

# Logs del último contenedor
docker logs $(docker ps -a -q -n 1)
```

### Ejecutar manualmente dentro del contenedor
```bash
docker run -it --rm -v $(pwd):/work jutge:latest /bin/bash
```

## Alternativas sin Docker

Si no tienes Docker instalado:
```bash
# Ejecutar directamente (sin aislamiento)
python3 src/judge.py submissions/estudiante1_sort_words.c test_cases/sort_words/tests.json
```

**Advertencia**: Sin Docker, un programa malicioso puede dañar el sistema.

## Próximas mejoras

- Timeout de proceso configurable
- Límites de IO disco
- Monitoreo de recursos en tiempo real
- Evaluación en paralelo (múltiples contenedores)
