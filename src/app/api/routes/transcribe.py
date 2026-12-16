from fastapi import APIRouter, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from src.app.schemas.voice import InstructionRequest, TranscribeFlowResponse
from src.app.services import groq_service, tasks_store
from src.app.services.executor import execute_instruction
from src.app.utils.language import normalize_transcription_language

router = APIRouter(tags=["transcribe"])


@router.get("/")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/transcribe", response_model=TranscribeFlowResponse)
async def transcribe_and_run_flow(request: Request) -> TranscribeFlowResponse:
    """Flujo completo de voz: audio (o texto) -> instrucción -> acción -> resultado.

    Es el endpoint que usa el frontend. Acepta:
    - multipart/form-data con `file` (audio) y `language` opcional, o
    - JSON con `transcription` (la opción manual del frontend).
    """
    content_type = request.headers.get("content-type", "")

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Missing audio field 'file'.")
        language = normalize_transcription_language(form.get("language"))
        data = await upload.read(groq_service.MAX_AUDIO_BYTES + 1)
        if not data:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The audio file is empty.")
        if len(data) > groq_service.MAX_AUDIO_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The audio file is too large (max 25 MB).")
        transcription = await run_in_threadpool(
            groq_service.transcribe_audio, upload.filename or "command.webm", data, language
        )
        if not transcription:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "No se detectó voz en el audio. Habla unos segundos y vuelve a intentarlo.")
    elif content_type.startswith("application/json"):
        try:
            body = InstructionRequest.model_validate(await request.json())
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Send JSON like {\"transcription\": \"...\"}.") from exc
        transcription = body.transcription.strip()
    else:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Use multipart/form-data with 'file' or JSON with 'transcription'.",
        )

    instruction = await run_in_threadpool(
        groq_service.interpret_instruction, transcription, tasks_store.list_tasks()
    )
    result = await run_in_threadpool(execute_instruction, instruction)
    return TranscribeFlowResponse(transcription=transcription, instruction=instruction, result=result)
