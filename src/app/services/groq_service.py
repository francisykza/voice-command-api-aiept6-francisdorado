"""Integración con Groq: transcribir audio e interpretar la orden en JSON.

Aquí NO se decide la intención con reglas escritas a mano (nada de
`if "añade" in texto`). Toda la decisión de enrutamiento viene de la respuesta
del LLM; el código solo comprueba que esa respuesta tiene la forma pedida.
"""

import json
import logging
from functools import lru_cache
from typing import Any

import groq
from fastapi import HTTPException, status
from groq import Groq

from src.app.core.config import get_settings
from src.app.schemas.voice import InstructionPayload

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 25 * 1024 * 1024  # límite de archivo de la API de Groq (nivel gratuito)
LLM_ATTEMPTS = 2  # una repetición si el modelo no devuelve un JSON válido

SYSTEM_PROMPT = """\
You are the routing brain of a voice-controlled to-do list API.
The user speaks a command (usually in Spanish, sometimes English or another language).
You receive the command and the CURRENT list of tasks. Decide which API call performs
the command and answer ONLY with one JSON object. Never answer with free text,
explanations, markdown or code fences.

Required format (exactly these three keys):
{"endpoint": "<path>", "method": "<HTTP method>", "params": { ... }}

Available actions:
1. List the tasks:            {"endpoint": "/tasks", "method": "GET", "params": {}}
2. Create a task:             {"endpoint": "/tasks", "method": "POST", "params": {"title": "<short title>"}}
   (add "done": true only if the user says the task is already finished)
3. Mark done / not done:      {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": <int>, "done": true|false}}
4. Rename a task:             {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": <int>, "title": "<new title>"}}
5. Replace a whole task:      {"endpoint": "/tasks/{task_id}", "method": "PUT", "params": {"task_id": <int>, "title": "<title>", "done": true|false}}
6. Delete a task:             {"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": <int>}}
7. Anything that is NOT about managing the task list (weather, jokes, greetings...):
                              {"endpoint": "/unknown", "method": "GET", "params": {}}

Rules:
- Keep the endpoint literally as "/tasks" or "/tasks/{task_id}" and put the number in params.task_id.
- To find task_id, look at the CURRENT tasks list and match by meaning. Use ONLY ids that appear in that list. Never invent an id.
- If the user refers to a task you cannot find in the list, use "task_id": null.
- Titles: short, in the user's language, without leading verbs such as "add"/"añade" and without trailing "to my list"/"a mi lista".
- Speech transcriptions can have small mistakes or missing punctuation; interpret the obvious meaning.

Examples (CURRENT tasks: [{"id": 1, "title": "Comprar leche", "done": false}, {"id": 2, "title": "Llamar al médico", "done": false}])
- "añade comprar pan a mi lista" -> {"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar pan"}}
- "qué tengo pendiente" -> {"endpoint": "/tasks", "method": "GET", "params": {}}
- "marca como hecha la tarea de la leche" -> {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": 1, "done": true}}
- "cambia llamar al médico por llamar al dentista" -> {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": 2, "title": "Llamar al dentista"}}
- "borra la tarea de la leche" -> {"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": 1}}
- "cuéntame un chiste" -> {"endpoint": "/unknown", "method": "GET", "params": {}}
"""


@lru_cache
def get_groq_client() -> Groq:
    settings = get_settings()
    return Groq(
        api_key=settings.groq_api_key,
        timeout=settings.request_timeout_seconds,
        max_retries=1,
    )


def _groq_error(exc: Exception) -> HTTPException:
    """Traduce un fallo del SDK de Groq a un error HTTP sin filtrar datos sensibles."""
    logger.warning("Groq call failed: %s", type(exc).__name__)
    if isinstance(exc, groq.APITimeoutError):
        return HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Groq tardó demasiado en responder.")
    if isinstance(exc, groq.AuthenticationError):
        return HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Groq rechazó la API key. Revisa GROQ_API_KEY en tu archivo .env.",
        )
    if isinstance(exc, groq.RateLimitError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Groq está limitando las peticiones. Prueba en unos segundos.")
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "No se pudo completar la llamada a Groq.")


def _parse_instruction(raw: str | None) -> InstructionPayload:
    """Comprueba que la respuesta del LLM tiene la forma {endpoint, method, params}."""
    if not raw:
        raise ValueError("empty response")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("response is not a JSON object")
    endpoint = data.get("endpoint")
    method = data.get("method")
    params = data.get("params")
    if params is None:
        params = {}
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("missing 'endpoint'")
    if not isinstance(method, str) or not method.strip():
        raise ValueError("missing 'method'")
    if not isinstance(params, dict):
        raise ValueError("'params' must be an object")
    return InstructionPayload(endpoint=endpoint.strip(), method=method.strip().upper(), params=params)


def interpret_instruction(transcription: str, current_tasks: list[dict[str, Any]]) -> InstructionPayload:
    """Pide al LLM que convierta la transcripción en {endpoint, method, params}."""
    settings = get_settings()
    client = get_groq_client()
    user_message = (
        f"CURRENT tasks: {json.dumps(current_tasks, ensure_ascii=False)}\n"
        f"User command: {transcription}\n"
        "Answer with the JSON object only."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]

    last_error = "unknown"
    for _ in range(LLM_ATTEMPTS):
        try:
            completion = client.chat.completions.create(
                model=settings.groq_model,
                messages=messages,
                temperature=0,
                max_tokens=300,
                response_format={"type": "json_object"},
            )
        except groq.APIError as exc:
            raise _groq_error(exc) from exc
        try:
            return _parse_instruction(completion.choices[0].message.content)
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            logger.warning("LLM returned an unusable answer: %s", last_error)

    raise HTTPException(
        status.HTTP_502_BAD_GATEWAY,
        f"El modelo no devolvió un JSON válido ({last_error}). Inténtalo de nuevo.",
    )


def transcribe_audio(filename: str, data: bytes, language: str | None) -> str:
    """Transcribe audio con Whisper (Groq) y devuelve el texto."""
    settings = get_settings()
    client = get_groq_client()
    options: dict[str, Any] = {
        "file": (filename, data),
        "model": settings.groq_transcription_model,
        "response_format": "json",
        "temperature": 0,
    }
    if language:
        options["language"] = language
    try:
        result = client.audio.transcriptions.create(**options)
    except groq.APIError as exc:
        raise _groq_error(exc) from exc
    return (getattr(result, "text", "") or "").strip()
