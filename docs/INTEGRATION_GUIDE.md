# 🚀 Integración Judge + API: Guía completa

## Propuesta de integración SOFIA

La API de servicio propuesta recibe entregas en `POST /service/v1/submissions` y permite consultar su estado en `GET /service/v1/jobs/{job_id}` con `X-Api-Key`. SOFIA conserva la identidad del alumno y decide el semáforo; Jutge devuelve los resultados de ejecución.

En los jobs completados, `exercise_version.source_version` y `exercise_version.tests_hash` identifican la configuración cargada por el worker. En runs anteriores que no guardaron la versión o el inventario de tests, la versión y los totales desconocidos son `null`; SOFIA debe tratar estos valores como desconocidos, no como cero. Esta propuesta requiere pruebas adicionales de integración y del despliegue antes de usarla con alumnado.

Un reintento con el mismo identificador externo, asignatura, ejercicio y contenido devuelve el mismo job. Si esos datos difieren, responde `409`; para ZIP se compara también el nombre del archivo. Este comportamiento debe acordarse con SOFIA.

## Novedad 2026-09-05: Tipo de entrega por ejercicio

Cada ejercicio publica `expected_submission_type` en `GET /exercises` y `GET /exercises/{id}`:

- `c_file`: el alumno solo puede enviar `.c`
- `zip_makefile`: el alumno solo puede enviar `.zip`

`POST /submissions` valida este campo y devuelve `400` si el formato enviado no coincide.

## Novedad 2026-09-05: Endpoint de retroaccio por tema

El endpoint principal para feedback de tema en alumnado pasa a ser:

- `GET /me/topic-retroaccions`

## Novedad 2026-07-03: Integracion por asignatura

Antes de listar temas/ejercicios, el cliente debe consultar las asignaturas del usuario:

1. `GET /subjects/me`
2. Elegir `subject_id` activo en UI
3. Consumir contenido filtrado:
  - `GET /topics?subject_id=...`
  - `GET /exercises?subject_id=...`
  - `GET /quiz-questions?subject_id=...`
  - `GET /me/progress?subject_id=...`
  - `GET /me/submissions?subject_id=...`

Si se consulta una asignatura no inscrita, la API retorna `403`.

### Flujo de descubrimiento e inscripcion (alumnado)

```mermaid
flowchart TD
  A[Launch LTI desde Atenea] --> B[GET /subjects/catalog]
  B --> C{Asignatura requiere password?}
  C -- No --> D[POST /subjects/{id}/enroll]
  C -- Si --> E[Alumno introduce password]
  E --> D
  D --> F[GET /subjects/me]
  F --> G[Seleccionar subject_id activo]
  G --> H[Consumir topics/exercises/progress por subject_id]
```

Respuestas utiles de `POST /subjects/{id}/enroll`:
- Inscripcion nueva: `{"ok": true, "message": "Inscripcio completada"}`
- Ya inscrito: `{"ok": true, "message": "Already enrolled"}`

## Novedad 2026-07-24: Launch LTI 1.1 (Atenea)

Jutge incorpora endpoint de launch LTI para integracion con Moodle/Atenea.

Flujo resumido:

1. Profesor configura plataforma LTI (`POST /lti/platforms`) con `consumer_key` y `consumer_secret`.
2. Atenea envia POST firmado a `POST /lti/launch`.
3. Jutge valida OAuth 1.0 (`HMAC-SHA1`).
4. Jutge mapea `user_id` LMS a usuario interno (auto-crea si no existe).
5. Jutge mapea `context_id` a asignatura interna:
  - Instructor: puede auto-crear asignatura/contexto si no existe mapeo.
  - Student: requiere mapeo ya existente.
6. Jutge devuelve JWT interno para consumir API normal.

Claims LTI usados actualmente:
- `oauth_consumer_key`
- `user_id`
- `roles`
- `context_id`
- `context_title`
- `resource_link_id`
- `lis_person_contact_email_primary` (opcional)
- `lis_person_name_full` / `ext_user_username`

### Parametro personalizado `target` en launch

En Atenea se configura como parametro personalizado con nombre `target`. El LMS lo transporta internamente como parametro LTI personalizado.

Targets soportados actualmente:
- `subjects`: abre el portal de asignaturas (`/subjects`) para profesor o alumno.
- `admin`: abre el panel admin (`/admin`) para profesor. Es equivalente a `exercises` a nivel de panel.
- `exercises`: abre el panel admin (`/admin`) para profesor. Se mantiene como alias historico de panel.
- `exercise:123` o `custom_exercise_id=123`: en profesorado abre `Entregues` con el filtro del ejercicio `123`; en alumnado abre `Ejercicis` con ese ejercicio ya preseleccionado.

Notas:
- Si no se envia `target`, se aplica el enrutado por rol habitual: profesor -> admin, alumno -> student.
- En alumnado, `admin` y `exercises` no se aplican y se mantiene flujo de alumno.
- Para ejercicios concretos, `exercise_id` es lo que realmente diferencia el destino.

## 📊 Códigos de Error Explicados

| Código | Significado | Ejemplo |
|--------|-----------|---------|
| **AC** | Accepted - Todos tests pasaron | ✅ |
| **WA** | Wrong Answer - Output incorrecto | Espera `3` pero devuelve `6` (multiplicó en lugar de sumar) |
| **CE** | Compile Error - No compila | Error de sintaxis, imports faltantes |
| **TLE** | Time Limit Exceeded - Tardó > timeout | Bucle infinito, algoritmo O(n²) muy lento |
| **RTE** | Runtime Error - Crash durante ejecución | SIGSEGV (puntero nulo), división por cero |
| **OOM** | Out of Memory - Agotó memoria | Alocó 10GB en un sistema limitado a 256MB |

## 🔄 Flujo completo: Usuario → API → Judge → DB

```
1. Usuario sube código C
   POST /submissions
   {
     "exercise_id": 1,
     "code": "#include <stdio.h>\nint main() { ... }"
   }

2. API llama a judge_v2.run_and_evaluate_all_tests()
   ├─ Compilar código (gcc)
   │  ├─ Éxito → vinculación y ejecución
   │  └─ Error → CE (compile_error guardado)
   │
   ├─ Para cada test:
   │  ├─ Ejecutar binario con input
   │  ├─ Capturar stdout/stderr/exit_code/time
   │  ├─ Detectar:
   │  │  ├─ Timeout → TLE
   │  │  ├─ OOMKiller (exit 137 en Docker) → OOM
   │  │  ├─ Exit != 0 (no timeout) → RTE
   │  │  └─ Comparar output con expected → AC/WA
   │  └─ Acumular resultados
   │
   └─ Determinar verdict final:
      AC: todos pasaron
      TLE/OOM/RTE/CE: si hay alguno de estos
      WA: si ninguno de arriba pero no todo pasó

3. API guarda Run en DB
   {
     "user_id": 1,
     "exercise_id": 1,
     "verdict": "AC",
     "passed": true,
     "details": {
       "results": [
         {"test_id": "t1", "passed": true, "details": "Exact match"},
         {"test_id": "t2", "passed": true, "details": "Exact match"}
       ],
       "compile_error": null
     },
     "duration_ms": 45
   }

4. Si verdict == AC y no existe completion:
   ├─ Crear UserExerciseCompletion
   ├─ Usuario progresa en ranking
   └─ Sistema registra progreso

5. Respuesta API:
   {
     "run_id": 42,
     "verdict": "AC",
     "passed": true,
     "details": { ... }
   }
```

## 📝 Ejemplos de Uso

### 1️⃣ Obtener token via Atenea LTI

```bash
# El LMS (Atenea) hace POST firmado a /lti/launch.
# La API responde con access_token y contexto de asignatura.
```

Respuesta:
```json
{
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "token_type": "bearer",
  "user_id": 12,
  "username": "atenea_student_2001",
  "role": "student",
  "subject_id": 5,
  "role_in_subject": "student"
}
```

Guarda el token: `TOKEN="eyJ0eXAiOiJKV1QiLCJhbGc..."`

### 3️⃣ Crear ejercicio (Sum)

```bash
TOKEN="eyJ0eXAiOiJKV1QiLCJhbGc..."

curl -X POST http://localhost:8000/exercises \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Sum Two Numbers",
    "level": "beginner",
    "description": "Add two integers from stdin and print result"
  }'
```

Respuesta:
```json
{
  "id": 1,
  "title": "Sum Two Numbers"
}
```

### 4️⃣ Crear test cases para el ejercicio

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

curl -X POST http://localhost:8000/test_cases \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "exercise_id": 1,
    "name": "Test 2",
    "content": {
      "input": "5 5\n",
      "expected": "10\n",
      "mode": "exact"
    }
  }'
```

### 5️⃣ Enviar submission (CODIGO CORRECTO)

```bash
TOKEN="eyJ0eXAiOiJKV1QiLCJhbGc..."

curl -X POST http://localhost:8000/submissions \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "exercise_id": 1,
    "code": "#include <stdio.h>\nint main() {\n    int a, b;\n    scanf(\"%d %d\", &a, &b);\n    printf(\"%d\\n\", a + b);\n    return 0;\n}"
  }'
```

Respuesta (AC):
```json
{
  "run_id": 1,
  "verdict": "AC",
  "passed": true,
  "details": {
    "results": [
      {"test_id": "Test 1", "passed": true, "details": "Exact match"},
      {"test_id": "Test 2", "passed": true, "details": "Exact match"}
    ],
    "compile_error": null
  }
}
```

### 6️⃣ Enviar submission (CODIGO INCORRECTO - WA)

```bash
curl -X POST http://localhost:8000/submissions \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "exercise_id": 1,
    "code": "#include <stdio.h>\nint main() {\n    int a, b;\n    scanf(\"%d %d\", &a, &b);\n    printf(\"%d\\n\", a * b);\n    return 0;\n}"
  }'
```

Respuesta (WA):
```json
{
  "run_id": 2,
  "verdict": "WA",
  "passed": false,
  "details": {
    "results": [
      {"test_id": "Test 1", "passed": false, "details": "Mismatch"},
      {"test_id": "Test 2", "passed": false, "details": "Mismatch"}
    ],
    "compile_error": null
  }
}
```

### 7️⃣ Enviar submission (CODIGO INVÁLIDO - CE)

```bash
curl -X POST http://localhost:8000/submissions \
  -H "Authorization: bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "exercise_id": 1,
    "code": "#include <stdio.h>\nint main() {\n    printf(\"missing closing paren\"\n    return 0;\n}"
  }'
```

Respuesta (CE):
```json
{
  "run_id": 3,
  "verdict": "CE",
  "passed": false,
  "details": {
    "results": [],
    "compile_error": "/tmp/...: error: expected ')' before 'return'\n..."
  }
}
```

### 8️⃣ Ver leaderboard

```bash
curl http://localhost:8000/leaderboard
```

Respuesta:
```json
[
  {
    "username": "alice",
    "completed_count": 1,
    "last_completed_at": "2026-02-23T10:30:45.123456"
  }
]
```

## 🐳 Ejecutar con Docker

```bash
# Levantar Postgres + API
docker-compose -f docker-compose-api.yml up

# En otra terminal, usar el token obtenido desde /lti/launch
TOKEN="<token_emitido_por_lti_launch>"

# Ahora usar $TOKEN en requests
curl -H "Authorization: bearer $TOKEN" http://localhost:8000/leaderboard
```

## ⚙️ Detalles técnicos

### judge_v2.py
- Ubicación: `src/judge_v2.py`
- Función principal: `run_and_evaluate_all_tests(source_code, tests_obj, timeout, workdir)`
- Genera `Verdict` enum: AC, WA, CE, TLE, RTE, OOM

### API endpoints que integran judge
- `POST /submissions` → despacha a `crud.evaluate_submission_with_judge()`
- Soporta dos modos:
  - Con `code`: evaluación real (llama a judge_v2)
  - Con `results`: evaluación simulada (testing)

### DB Models
- `Run`: Almacena cada intento (verdict, passed, details, duration_ms, memory_kb)
- `UserExerciseCompletion`: Registra cuando un usuario supera un ejercicio por primera vez
- `TestCase`: Almacena contenido de tests en JSON

## 🔮 Próximos pasos

- [ ] Worker asincrónico en cola (RabbitMQ/Celery) para evaluar en background
- [ ] Timeout global por studiant + limites de recursos (Docker)
- [ ] Pass rules: determinar si usuario ha alcanzado cierto level
- [ ] Webhooks: notificar cuando completa ejercicio/level
- [ ] Analytics: dashboard de progreso por estudiante/curso/ejercicio
