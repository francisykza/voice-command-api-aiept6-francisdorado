"""Ejecuta la instrucción que devolvió el LLM sobre el almacén de tareas.

Reutiliza las mismas funciones que los endpoints /tasks, así que el resultado
es idéntico al de llamar a esos endpoints directamente.
"""

import re
from typing import Any

from fastapi import HTTPException, status
from pydantic import ValidationError

from src.app.schemas.voice import InstructionPayload, TaskCreate, TaskReplace, TaskUpdate
from src.app.services import tasks_store

# "/tasks", "/tasks/{task_id}" o "/tasks/3" (por si el modelo pone el número en la ruta).
_ENDPOINT = re.compile(r"^/tasks(?:/(?P<id>\{task_id\}|\d+))?/?$")


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail)


def _task_id(path_id: str | None, params: dict[str, Any]) -> int:
    raw = params.get("task_id")
    if raw is None and path_id and path_id.isdigit():
        raw = path_id
    if raw is None or isinstance(raw, bool):
        raise _unprocessable("No pude identificar de qué tarea hablas. Prueba a decir su nombre con más detalle.")
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise _unprocessable("El identificador de la tarea no es válido.") from None


def _validate(model: type, data: dict[str, Any]):
    try:
        return model(**data)
    except ValidationError as exc:
        fields = ", ".join(str(err["loc"][-1]) for err in exc.errors() if err["loc"])
        raise _unprocessable(f"Faltan datos o no son válidos ({fields}).") from exc


def execute_instruction(instruction: InstructionPayload) -> Any:
    match = _ENDPOINT.fullmatch(instruction.endpoint)
    method = instruction.method.upper()
    params = instruction.params

    if not match:
        raise _unprocessable("No he entendido la orden: no se parece a ninguna acción de la lista de tareas.")
    path_id = match.group("id")

    if path_id is None:
        if method == "GET":
            return tasks_store.list_tasks()
        if method == "POST":
            body = _validate(TaskCreate, {k: v for k, v in params.items() if k in ("title", "done")})
            return tasks_store.create_task(body.title, body.done)
    else:
        if method == "PUT":
            task_id = _task_id(path_id, params)
            body = _validate(TaskReplace, {k: v for k, v in params.items() if k in ("title", "done")})
            return tasks_store.replace_task(task_id, body.title, body.done)
        if method == "PATCH":
            task_id = _task_id(path_id, params)
            body = _validate(TaskUpdate, {k: v for k, v in params.items() if k in ("title", "done")})
            if body.title is None and body.done is None:
                raise _unprocessable("No he entendido qué quieres cambiar de la tarea.")
            return tasks_store.update_task(task_id, body.title, body.done)
        if method == "DELETE":
            task_id = _task_id(path_id, params)
            tasks_store.delete_task(task_id)
            return {"message": f"Task {task_id} deleted"}

    raise _unprocessable(f"Acción no soportada: {method} {instruction.endpoint}.")
