from fastapi import APIRouter, HTTPException, status

from src.app.schemas.voice import Task, TaskCreate, TaskReplace, TaskUpdate
from src.app.services import tasks_store

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[Task])
def get_tasks() -> list[dict]:
    return tasks_store.list_tasks()


@router.post("", response_model=Task, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate) -> dict:
    return tasks_store.create_task(payload.title, payload.done)


@router.put("/{task_id}", response_model=Task)
def replace_task(task_id: int, payload: TaskReplace) -> dict:
    return tasks_store.replace_task(task_id, payload.title, payload.done)


@router.patch("/{task_id}", response_model=Task)
def update_task(task_id: int, payload: TaskUpdate) -> dict:
    if payload.title is None and payload.done is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Send at least one field to update: 'title' and/or 'done'.",
        )
    return tasks_store.update_task(task_id, payload.title, payload.done)


@router.delete("/{task_id}")
def delete_task(task_id: int) -> dict[str, str]:
    tasks_store.delete_task(task_id)
    return {"message": f"Task {task_id} deleted"}
