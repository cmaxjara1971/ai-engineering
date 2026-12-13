import hashlib
import json
from pathlib import Path

import structlog
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.schemas.estimation import EstimationRequest, PromptVersion

log = structlog.get_logger()
environment = Environment(
    loader=FileSystemLoader(Path(__file__).parent),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_estimation_prompt(
    request: EstimationRequest, version: PromptVersion = "v1"
) -> tuple[str, str]:
    """Render app-controlled instructions separately from the project's data."""
    directory = f"estimation/{version}"
    options = request.model_dump(
        mode="json", include={"project_type", "detail_level", "output_format"}
    )
    system = environment.get_template(f"{directory}/system.j2").render(**options)
    user = environment.get_template(f"{directory}/user.j2").render(
        description=request.description,
        reference_projects=request.reference_projects,
    )
    payload = json.dumps([system, user], ensure_ascii=False).encode("utf-8")
    log.info(
        "prompt_rendered", prompt_version=version, prompt_hash=hashlib.sha256(payload).hexdigest()
    )
    return system, user
