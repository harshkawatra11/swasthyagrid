from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_public_agent
from app.core.config import get_settings
from app.schemas.recommendation import AskRequest, AskResponse

router = APIRouter(prefix="/api/v1", tags=["Citizen Services"])


@router.post(
    "/public-chat",
    response_model=AskResponse,
    summary="Citizen AI Chat",
    description=(
        "Open-access AI endpoint for citizens and patients. "
        "Uses Gemini 2.5 Flash with emergency guidance and Google Maps PHC-finder tools. "
        "Fully isolated from district operational data."
    ),
)
def public_chat(body: AskRequest, agent=Depends(get_public_agent)):
    settings = get_settings()
    if not settings.gemini_api_key and not settings.bedrock_enabled:
        raise HTTPException(
            status_code=503,
            detail="The health assistant is currently unavailable. No language model is configured on the server.",
        )
    return agent.ask(body.message)
