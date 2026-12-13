"""Pruebas de plantillas. Solo se renderiza texto local."""

import hashlib
import json
from unittest.mock import Mock

import pytest
from jinja2 import UndefinedError

from app.prompts.loader import render_estimation_prompt
from app.schemas.estimation import EstimationRequest

DESCRIPTION = "Biblioteca Lumbre: buscar libros por autor y exportar el catálogo a CSV."


def render(*, detail="medium", output="phases_table", version="v1", **fields):
    request = EstimationRequest(
        description=DESCRIPTION,
        project_type="internal_tool",
        detail_level=detail,
        output_format=output,
        **fields,
    )
    return render_estimation_prompt(request, version=version)


def test_description_is_literal_and_only_in_user_message():
    system, user = render()
    assert f"<project_description>\n{DESCRIPTION}\n</project_description>" in user
    assert DESCRIPTION not in system
    assert "internal_tool" in system
    assert "Taller de bicicletas" in system and "Observatorio de aves" in system


def test_table_and_narrative_use_different_instructions():
    table, _ = render(output="phases_table")
    narrative, _ = render(output="narrative")
    assert "phases_table" in table and "phases_table" not in narrative
    assert "narrative" in narrative and "narrative" not in table


def test_assumptions_per_phase_only_for_detailed_estimates():
    detailed, _ = render(detail="detailed")
    summary, _ = render(detail="summary")
    assert "assumptions for each phase" in detailed
    assert "assumptions for each phase" not in summary


def test_missing_template_data_is_an_error():
    incomplete = EstimationRequest.model_construct(description=DESCRIPTION)
    with pytest.raises(UndefinedError):
        render_estimation_prompt(incomplete)


def test_version_two_changes_the_instructions_and_keeps_user_data():
    system, user = render()
    alternative, same_user = render(version="v2")
    assert system != alternative
    assert same_user == user


def test_render_logs_only_version_and_content_fingerprint(monkeypatch):
    log = Mock()
    monkeypatch.setattr("app.prompts.loader.log", log)
    system, user = render(version="v2")
    payload = json.dumps([system, user], ensure_ascii=False).encode("utf-8")
    log.info.assert_called_once_with(
        "prompt_rendered", prompt_version="v2", prompt_hash=hashlib.sha256(payload).hexdigest()
    )


def test_reference_projects_are_optional_and_only_in_user_message():
    baseline, plain = render()
    system, user = render(
        reference_projects=[
            {
                "name": "Archivo de partituras",
                "description": "Catálogo por compositor",
                "hours": 48,
            },
            {"name": "Videoteca", "description": "Exportación de películas", "hours": 12},
        ]
    )
    assert baseline == system
    assert "<reference_projects>" not in plain
    assert "<reference_projects>" in user
    assert "Archivo de partituras" in user and "48" in user
    assert "Videoteca" in user and "12" in user
