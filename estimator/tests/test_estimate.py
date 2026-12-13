"""Contrato HTTP con el adaptador del proveedor sustituido por un doble local."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import anthropic
import pytest

from app.services import llm_service

REQUEST = {
    "description": "La biblioteca Lumbre necesita buscar libros por autor y exportar a CSV.",
    "project_type": "internal_tool",
    "detail_level": "detailed",
    "output_format": "line_items",
}
ENDPOINT = "/api/v1/estimate"


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_estimate_returns_text_and_selected_version(client, monkeypatch, version):
    provider = Mock(return_value="Total estimado: 20 horas.")
    monkeypatch.setattr(llm_service, "_call_openai", provider)
    params = {} if version == "v1" else {"prompt_version": version}
    response = client.post(ENDPOINT, json=REQUEST, params=params)

    assert response.status_code == 200
    assert response.json() == {"text": provider.return_value, "prompt_version": version}
    provider.assert_called_once()
    system, user = provider.call_args.kwargs["messages"]
    assert system["role"] == "system" and "line_items" in system["content"]
    assert user["role"] == "user" and REQUEST["description"] in user["content"]
    assert REQUEST["description"] not in system["content"]


@pytest.mark.parametrize(
    "changes",
    [
        {"description": "x" * 19},
        {"description": " " * 30},
        {"description": "x" * 2001},
        {"project_type": "MOBILE_APP"},
        {"detail_level": "alto"},
        {"output_format": "csv"},
        {"reference_projects": [{"name": "X", "description": "Y", "hours": -1}]},
    ],
)
def test_rejects_invalid_form_before_calling_provider(client, monkeypatch, changes):
    provider = Mock()
    monkeypatch.setattr(llm_service, "_call_openai", provider)
    assert client.post(ENDPOINT, json=REQUEST | changes).status_code == 422
    provider.assert_not_called()


def test_unknown_prompt_version_is_rejected(client, monkeypatch):
    provider = Mock()
    monkeypatch.setattr(llm_service, "_call_openai", provider)
    assert client.post(ENDPOINT, json=REQUEST, params={"prompt_version": "v3"}).status_code == 422
    provider.assert_not_called()


def test_provider_error_does_not_disclose_input(client, monkeypatch, capsys):
    provider = Mock(side_effect=RuntimeError(REQUEST["description"]))
    monkeypatch.setattr(llm_service, "_call_openai", provider)
    response = client.post(ENDPOINT, json=REQUEST)
    assert response.status_code == 502
    assert REQUEST["description"] not in response.text + capsys.readouterr().out


@pytest.mark.parametrize("length", [20, 2000])
def test_description_limits_are_inclusive(client, monkeypatch, length):
    provider = Mock(return_value="Estimación de prueba")
    monkeypatch.setattr(llm_service, "_call_openai", provider)
    response = client.post(ENDPOINT, json=REQUEST | {"description": "x" * length})
    assert response.status_code == 200
    provider.assert_called_once()


@pytest.mark.parametrize("reason", ["end_turn", "max_tokens"])
def test_anthropic_request_and_completion(client, monkeypatch, reason):
    settings = llm_service.get_settings().model_copy(update={"LLM_PROVIDER": "anthropic"})
    monkeypatch.setattr(llm_service, "get_settings", lambda: settings)
    sdk = MagicMock()
    monkeypatch.setattr(anthropic, "Anthropic", sdk)
    create = sdk.return_value.__enter__.return_value.messages.create
    create.return_value = SimpleNamespace(
        stop_reason=reason,
        usage=SimpleNamespace(input_tokens=30, output_tokens=8),
        content=[SimpleNamespace(type="text", text="Total: 20 horas.")],
    )
    response = client.post(ENDPOINT, json=REQUEST)
    create.assert_called_once()
    payload = create.call_args.kwargs
    assert REQUEST["description"] not in payload["system"]
    (message,) = payload["messages"]
    assert message["role"] == "user" and REQUEST["description"] in message["content"]
    if reason == "end_turn":
        assert response.json() == {"text": "Total: 20 horas.", "prompt_version": "v1"}
    else:
        assert response.status_code == 502
        assert "20 horas" not in response.text
