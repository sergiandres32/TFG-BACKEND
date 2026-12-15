# Propuesta SOFIA: trazabilidad del worker

Al cargar la configuración de una evaluación, el worker conserva en el run la versión de origen, el hash de tests y un inventario mínimo de identificadores y visibilidad. Esto evita que una reimportación posterior modifique el resumen histórico. No se guarda la entrada ni la respuesta esperada en ese inventario. La versión corresponde al momento en que el worker carga el ejercicio, no al momento del envío; la concurrencia con importaciones requiere pruebas adicionales.

La regresión aislada se ejecuta con `python3 dev-tools/test_sofia_result_version.py`; requiere las dependencias de la API, `httpx<0.28` compatible con Starlette y GCC. Crea una base SQLite temporal y usa ejecución local de prueba, sin necesitar el stack activo.

# 🚀 Sistema Async: API + Worker + Docker

Arquitectura de tres servicios persistentes (DB, API y worker) que procesan submissions de forma asíncrona. Cada job ejecuta el juez en un cuarto contenedor efímero, separado y limitado:

```
┌─────────────────────────────────────────────────────────────────┐
│                    Docker Compose (3 servicios)                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ db (Postgres)                                             │  │
│  │ - Puerto: 5432                                            │  │
│  │ - Almacena: users, exercises, tests, runs, jobs, compl.  │  │
│  └───────────────────────────────────────────────────────────┘  │
│           ▲                           ▲                          │
│           │                           │                          │
│  ┌────────┴────────────┐  ┌──────────┴──────────────┐           │
│  │ api (FastAPI)       │  │ worker (Judge Loop)     │           │
│  │ - Puerto: 8000      │  │ - Sin puerto            │           │
│  │ - Endpoints:        │  │ - Lee Jobs pendientes   │           │
│  │   POST /users       │  │ - Lanza sandbox/job   │           │
│  │   POST /token       │  │ - Guarda resultados    │           │
│  │   POST /exercises   │  │ - Polling: 2s          │           │
│  │   POST /test_cases  │  │                         │           │
│  │   POST /submissions │  │ (Montaje: docker.sock) │           │
│  │   GET  /jobs/{id}   │  │ para exec en aislado    │           │
│  │   GET  /leaderboard │  └─────────────────────────┘           │
│  └─────────────────────┘                                         │
│           ▲                                                      │
│           │ (Cliente hace POST /submissions)                    │
│     [Usuario/Frontend]                                           │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

## 🔄 Flujo de Evaluación Asincrónica

```
1. Usuario POST /submissions {exercise_id, code}
   └─> API crea Job(status=pending) en DB
   └─> API responde: {job_id: 42, status: "pending"}

2. Usuario puede hacer polling: GET /jobs/42
   └─> Respuesta: {status: "pending"} | {status: "evaluating"} | {status: "completed", run_id: 100}

3. Worker (loop cada 2s):
   └─> Lee Jobs con status=pending (batch de 5)
   └─> Para cada job:
       ├─ Marca como "evaluating"
      ├─ Lanza un contenedor efímero con la imagen JUDGE_EXECUTION_IMAGE
      │  └─ 512 MiB, 1 CPU, 64 PIDs, network=none, rootfs read-only
      │     tmpfs /tmp acotado, sin mounts/socket del host
       ├─ Crea Run(verdict, passed, details)
       ├─ Si passed: crea UserExerciseCompletion
       └─ Marca job como "completed" con run_id

4. Usuario GET /jobs/42
   └─> Respuesta: {status: "completed", run_id: 100}

5. Usuario consulta resultado: GET /runs/100 (endpoint extra)
   └─> Respuesta: {verdict: "AC", passed: true, details: {...}}
```

## 📋 Tabla Jobs (flujo de estado)

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id` | int | Job único |
| `user_id` | int | Quién envió |
| `exercise_id` | int | Qué ejercicio |
| `code` | string | Código C (le...7000 chars) |
| `status` | enum | `pending` → `evaluating` → `completed`/`failed` |
| `run_id` | int | Linkea a Run si completado |
| `error_message` | string | Si falló |
| `created_at` | datetime | Timestamp creación |
| `started_at` | datetime | Cuándo empezó worker |
| `completed_at` | datetime | Cuándo terminó |

## 🐳 Levantar sistema completo

```bash
docker-compose -f docker-compose-api.yml up
```

Espera a que los 3 servicios levanten:
- `db` listo: `"database system is ready to accept connections"`
- `api` listo: `"Uvicorn running on 0.0.0.0:8000"`
- `worker` listo: `"Starting judge worker"`

## 📝 Ejemplo completo (curl)

### 1. Crear usuario

```bash
curl -X POST http://localhost:8000/users \
  -H "Content-Type: application/json" \
  -d '{
    "username": "alice",
    "email": "alice@test.com",
    "password": "pass123"
  }'
```

### 2. Login y obtener token

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=alice&password=pass123" | jq -r '.access_token')

echo "Token: $TOKEN"
```

### 3. Crear ejercicio

```bash
curl -X POST http://localhost:8000/exercises \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Sum Numbers",
    "level": "beginner",
    "description": "Add two integers"
  }'
```

Respuesta: `{"id": 1, "title": "Sum Numbers"}`

### 4. Crear test cases

```bash
curl -X POST http://localhost:8000/test_cases \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "exercise_id": 1,
    "name": "Test 1",
    "content": {
      "input": "1 2\n",
      "expected": "3\n",
      "mode": "exact"
    }
  }'
```

Repite para `"input": "5 5\n", "expected": "10\n"`

### 5. Enviar submission (asincrónico)

```bash
JOB_ID=$(curl -s -X POST http://localhost:8000/submissions \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "exercise_id": 1,
    "code": "#include <stdio.h>\nint main() {\n    int a, b;\n    scanf(\"%d %d\", &a, &b);\n    printf(\"%d\\n\", a + b);\n    return 0;\n}"
  }' | jq -r '.job_id')

echo "Job ID: $JOB_ID"
```

Respuesta inmediata: `{"job_id": 1, "status": "pending"}`

### 6. Polling: esperar resultado

```bash
while true; do
  STATUS=$(curl -s -H "Authorization: bearer $TOKEN" http://localhost:8000/jobs/$JOB_ID | jq '.status')
  echo "Status: $STATUS"
  
  if [[ "$STATUS" == '"completed"' ]]; then
    curl -s -H "Authorization: bearer $TOKEN" http://localhost:8000/jobs/$JOB_ID | jq .
    break
  fi
  
  sleep 1
done
```

Progresión:
```
Status: "pending"
Status: "pending"
Status: "evaluating"
Status: "evaluating"
Status: "completed"
{
  "id": 1,
  "user_id": 1,
  "exercise_id": 1,
  "status": "completed",
  "run_id": 100,
  "error_message": null,
  "created_at": "2026-02-23T10:30:45",
  "completed_at": "2026-02-23T10:31:02"
}
```

## 🔍 Logs

Ver en tiempo real qué hace cada servicio:

```bash
# API logs
docker-compose -f docker-compose-api.yml logs -f api

# Worker logs
docker-compose -f docker-compose-api.yml logs -f worker

# DB logs
docker-compose -f docker-compose-api.yml logs -f db
```

Worker mostrará:
```
[Worker] Processing job 1 (user=1, exercise=1)
[Worker] Job 1 completed with verdict AC
```

## ⚙️ Configuración del Worker

En `docker-compose-api.yml` → servicio `worker`:

```yaml
command: python3 src/worker.py --poll-interval 2 --batch-size 5
```

- `--poll-interval 2` = chequea DB cada 2 segundos
- `--batch-size 5` = procesa máx 5 jobs por ciclo

Aumentar `batch-size` si hay muchos submissions; bajar `poll-interval` si quieres respuestas más rápidas.

## Aislamiento por job

El worker usa el SDK de Docker contra el socket del daemon y crea un contenedor nuevo para cada entrega. El programa del alumno no se ejecuta en el contenedor del worker ni recibe el socket Docker. El payload viaja por stdin con longitud explícita para no depender de cómo el daemon propaga EOF por el canal attach.

Límites por defecto, configurables en el entorno del worker:
- Memoria: `JUDGE_DOCKER_MEMORY=512m` y swap limitada al mismo valor.
- CPU: `JUDGE_DOCKER_CPUS=1`.
- Procesos: `JUDGE_DOCKER_PIDS_LIMIT=64`.
- Red: deshabilitada (`--network=none`).
- Root filesystem: solo lectura; `/tmp` es tmpfs limitado, con ejecución habilitada para los binarios compilados.
- Seguridad: `cap-drop=ALL`, `no-new-privileges`, UID/GID sin privilegios y sin bind mounts.
- Timeout total del job: `JUDGE_DOCKER_JOB_TIMEOUT` (por defecto 300 s); cada test conserva además su timeout del judge.

El contenedor se elimina con `--rm`. Si Docker no está disponible o el runner falla, el worker marca el job como fallido; nunca hace fallback a ejecutar el código localmente.

El modo `JUDGE_EXECUTION_MODE=local` existe solo para pruebas unitarias aisladas y no debe configurarse en despliegues.

Si el código intenta:
- **Alocate > 512MB**: OOMKiller lo mata → Run.verdict = "OOM"
- **Bucle infinito**: Timeout → Run.verdict = "TLE"
- **Crash**: Exit != 0 → Run.verdict = "RTE"
- **Sintaxis inválida**: No compila → Run.verdict = "CE"

## 📊 Leaderboard

```bash
curl http://localhost:8000/leaderboard | jq .
```

Respuesta ordenada por:
1. Ejercicios completados (desc)
2. Timestamp del último completed (asc, más antiguo = mejor = llegó primero)

```json
[
  {
    "username": "alice",
    "completed_count": 2,
    "last_completed_at": "2026-02-23T10:31:02"
  },
  {
    "username": "bob",
    "completed_count": 1,
    "last_completed_at": "2026-02-23T10:35:20"
  }
]
```

## 🛑 Parar todo

```bash
docker-compose -f docker-compose-api.yml down
```

Borra contenedores pero mantiene volumen de datos (Postgres persiste).

Limpiar todo (incluyendo datos):
```bash
docker-compose -f docker-compose-api.yml down -v
```

## 📌 Notas

- Worker necesita acceso a Docker socket (`/var/run/docker.sock`) para ejecutar submissions en Docker aislado
- Si Docker no está disponible, worker cae a ejecución local (menos seguro pero funciona)
- Cada Job es independiente; fácil de escalar añadiendo más workers
- Para producción: usar Redis/RabbitMQ en lugar de polling a DB
