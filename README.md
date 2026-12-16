# Voice Command API — Habla con tu lista de tareas

Backend en **FastAPI** para una interfaz de voz que gestiona una lista de tareas.
El frontend (carpeta `frontend/`, ya construido y sin modificar) graba la voz, y este
backend la convierte en una acción sobre la lista:

```
voz ──► Whisper (Groq) ──► texto ──► LLM (Groq) ──► {endpoint, method, params} ──► acción sobre /tasks ──► resultado
```

## Qué hace

- **5 endpoints de tareas** (`GET`, `POST`, `PUT`, `PATCH`, `DELETE` en `/tasks`) con almacenamiento **en memoria**
  (una lista de Python a nivel de módulo; sin base de datos; se vacía al reiniciar el servidor).
- **`POST /instruction`**: recibe `{"transcription": "..."}`, llama a la API de Groq y devuelve el JSON de enrutamiento
  `{"endpoint": ..., "method": ..., "params": ...}`. Solo interpreta; no ejecuta nada.
- **`POST /transcribe`**: el flujo completo que usa el frontend. Acepta audio (`multipart/form-data` con `file` y `language`
  opcional) o texto (`{"transcription": "..."}`), lo transcribe, pide la instrucción al LLM, la ejecuta y devuelve
  `{transcription, instruction, result}`.
- **CORS** limitado a los orígenes del frontend (`ALLOWED_ORIGINS`).

## Cómo funciona `/instruction`

El system prompt (`src/app/services/groq_service.py`) obliga al modelo a responder **solo con un objeto JSON** y le explica
las acciones posibles. Decisiones de diseño:

- **Sin reglas escritas a mano.** No hay `if "añade" in texto`: toda la decisión viene del LLM.
- **El LLM recibe la lista actual de tareas** (`id`, `title`, `done`) para poder traducir "borra la de la leche" a un
  `task_id` real. Se le prohíbe inventar IDs.
- **Modo JSON de Groq** (`response_format={"type": "json_object"}`) con `temperature=0`. Ese modo no valida el esquema,
  así que el código comprueba que llegan `endpoint`, `method` y `params`, y **repite la petición una vez** si no.
- **Órdenes que no son de tareas** ("cuéntame un chiste") devuelven `/unknown`; al ejecutarse dan un `422` claro y no
  cambian nada.
- Si Groq falla, el error sale limpio (`502`, `503` o `504`) sin mostrar la API key.

Formato de las respuestas del LLM:

| Orden | JSON |
|---|---|
| "añade comprar leche" | `{"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}}` |
| "qué tengo pendiente" | `{"endpoint": "/tasks", "method": "GET", "params": {}}` |
| "marca la de la leche como hecha" | `{"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": 1, "done": true}}` |
| "borra la de la leche" | `{"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": 1}}` |

## Códigos HTTP

| Endpoint | Éxito | Errores |
|---|---|---|
| `GET /tasks` | 200 | |
| `POST /tasks` | 201 | 422 (falta `title` o está vacío) |
| `PUT /tasks/{id}` | 200 | 404, 422 (hacen falta `title` y `done`) |
| `PATCH /tasks/{id}` | 200 | 404, 400 (ningún campo a cambiar), 422 |
| `DELETE /tasks/{id}` | 200 con mensaje | 404 |
| `POST /instruction` | 200 | 422, 502/503/504 (fallo de Groq) |
| `POST /transcribe` | 200 | 400, 413, 415, 422, 404, 502/503/504 |

Los IDs son únicos y **no se reutilizan** aunque borres tareas.

## Puesta en marcha

Necesitas Python 3.11+ y una API key gratuita de Groq (<https://console.groq.com>).

```bash
# 1. Configuración (la API key va en .env, que NO se sube a git)
cp .env.example .env
#    abre .env y pon tu clave en GROQ_API_KEY

# 2. Backend (desde la raíz del repositorio)
uv sync
uv run uvicorn src.main:app --reload --port 8000
#    documentación interactiva: http://127.0.0.1:8000/docs

# 3. Frontend (otra terminal)
cd frontend
cp .env.example .env        # VITE_API_BASE_URL=http://127.0.0.1:8000
npm install
npm run dev                 # http://localhost:5173
```

Sin `uv`: `python -m venv .venv`, activar el entorno, `pip install fastapi "uvicorn[standard]" groq httpx python-multipart pydantic-settings python-dotenv`, y `uvicorn src.main:app --reload`.

## Pruebas

Las pruebas simulan a Groq, así que **no gastan cuota ni necesitan tu clave**:

```bash
uv run --with pytest pytest -q
```

Cubren los cinco endpoints, los IDs, los códigos de error, el flujo completo con audio y texto, los fallos de Groq y CORS.

## Estructura

```
src/
├── main.py                      # punto de entrada (uvicorn src.main:app)
└── app/
    ├── main.py                  # crea la app, CORS y routers
    ├── core/config.py           # variables de entorno (.env)
    ├── schemas/voice.py         # modelos Pydantic
    ├── api/routes/              # tasks.py · instruction.py · transcribe.py
    ├── services/
    │   ├── tasks_store.py       # lista `tasks` en memoria
    │   ├── groq_service.py      # prompt + llamadas a Groq
    │   └── executor.py          # ejecuta la instrucción sobre las tareas
    └── utils/language.py
tests/                           # pruebas con Groq simulado
frontend/                        # interfaz de voz (proporcionada, sin modificar)
```

## Seguridad

- La API key vive solo en `.env`, que está en `.gitignore`. `.env.example` solo trae un valor de relleno.
- CORS permite únicamente los orígenes de `ALLOWED_ORIGINS`.
