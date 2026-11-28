"""Voice stock register endpoints. The spoken path uses /ws/voice in register mode;
these serve typed entries, edits, confirm and the day's history."""

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_llm_router, get_logistics_service, get_register_service
from app.core.config import get_settings
from app.llm.router import LlmRouter
from app.register.models import CommitRequest, CommitResult, DraftRequest, RegisterDraft
from app.register.service import RegisterService
from app.voice.providers import SpeechChain

router = APIRouter(prefix="/register", tags=["register"])


@router.get("/status")
def status(llm: LlmRouter = Depends(get_llm_router)):
    """Which speech and language providers have keys. Empty lists mean "key not set"."""
    chain = SpeechChain(get_settings())
    return {
        "speech": [{"stt": chain.stt_label(n), "tts": chain.tts_label(n)} for n in chain.names()],
        "llm": [p.label for p in llm.providers],
        "parser": "model first, rules as fallback" if llm.configured else "rules",
    }


@router.post("/draft", response_model=RegisterDraft)
async def draft(body: DraftRequest, service: RegisterService = Depends(get_register_service)):
    return await service.draft_from_transcript(body.facility_id, body.transcript, body.language)


@router.post("/commit", response_model=CommitResult)
def commit(
    body: CommitRequest,
    request: Request,
    service: RegisterService = Depends(get_register_service),
):
    mirror = get_logistics_service(request) if request.query_params.get("demo_session") else None
    return service.commit(body.draft_id, body.lines, mirror=mirror)


@router.get("/history")
def history(facility_id: str | None = None, service: RegisterService = Depends(get_register_service)):
    return {"entries": service.history(facility_id)}
