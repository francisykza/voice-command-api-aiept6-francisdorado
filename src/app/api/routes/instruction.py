from fastapi import APIRouter

from src.app.schemas.voice import InstructionPayload, InstructionRequest
from src.app.services import groq_service, tasks_store

router = APIRouter(tags=["instruction"])


@router.post("/instruction", response_model=InstructionPayload)
def route_instruction(payload: InstructionRequest) -> InstructionPayload:
    """Convierte una transcripción en la llamada de API que debe hacerse.

    Solo interpreta: devuelve {endpoint, method, params}. No ejecuta nada.
    """
    return groq_service.interpret_instruction(payload.transcription, tasks_store.list_tasks())
