"""Almacén de tareas en memoria.

No hay base de datos ni archivos: los datos viven en la lista `tasks`, a nivel de
módulo, y se pierden cada vez que el servidor se reinicia (es lo esperado).
"""

from threading import Lock

tasks: list[dict] = []

_lock = Lock()
_next_id = 1  # contador que nunca baja: un ID borrado no se reutiliza


class TaskNotFoundError(Exception):
    def __init__(self, task_id: int) -> None:
        super().__init__(f"Task {task_id} not found")
        self.task_id = task_id


def reset() -> None:
    """Vacía el almacén y reinicia los IDs (útil para las pruebas)."""
    global _next_id
    with _lock:
        tasks.clear()
        _next_id = 1


def list_tasks() -> list[dict]:
    with _lock:
        return [dict(task) for task in tasks]


def create_task(title: str, done: bool = False) -> dict:
    global _next_id
    with _lock:
        task = {"id": _next_id, "title": title, "done": done}
        _next_id += 1
        tasks.append(task)
        return dict(task)


def _find(task_id: int) -> dict:
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise TaskNotFoundError(task_id)


def replace_task(task_id: int, title: str, done: bool) -> dict:
    with _lock:
        task = _find(task_id)
        task["title"] = title
        task["done"] = done
        return dict(task)


def update_task(task_id: int, title: str | None = None, done: bool | None = None) -> dict:
    with _lock:
        task = _find(task_id)
        if title is not None:
            task["title"] = title
        if done is not None:
            task["done"] = done
        return dict(task)


def delete_task(task_id: int) -> None:
    with _lock:
        task = _find(task_id)
        tasks.remove(task)
