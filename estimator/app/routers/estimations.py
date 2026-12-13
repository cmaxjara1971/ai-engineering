from fastapi import APIRouter, HTTPException

from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import EstimationRequest, EstimationResponse, PromptVersion
from app.services.llm_service import LLMServiceError, generate_estimation

router = APIRouter(prefix="/api/v1", tags=["estimations"])


@router.post("/estimate", response_model=EstimationResponse)
def create_estimation(
    request: EstimationRequest, prompt_version: PromptVersion = "v1"
) -> EstimationResponse:
    """Build a versioned prompt from the form and return the provider's text."""
    system, user = render_estimation_prompt(request, version=prompt_version)
    try:
        text = generate_estimation(system, user)
    except LLMServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return EstimationResponse(text=text, prompt_version=prompt_version)
