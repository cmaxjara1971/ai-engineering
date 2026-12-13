"""Exercise the Streamlit form with synthetic data and a local HTTP double."""

from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"
DESCRIPTION = "La biblioteca Lumbre necesita gestionar las reservas y devoluciones de libros."
ESTIMATE = "Desarrollo del módulo de reservas y devoluciones en 24 horas."
URL = "http://127.0.0.1:8000/api/v1/estimate"


@pytest.fixture
def post(monkeypatch):
    monkeypatch.delenv("ESTIMATOR_API_BASE_URL", raising=False)
    mock = Mock(
        return_value=httpx.Response(
            200,
            request=httpx.Request("POST", URL),
            json={"text": ESTIMATE, "prompt_version": "v1"},
        )
    )
    monkeypatch.setattr(httpx, "post", mock)
    return mock


def test_submit_form_once_with_selected_options(post):
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    app.text_area[0].set_value(DESCRIPTION)
    app.selectbox(key="project_type").select("Herramienta interna")
    app.selectbox(key="detail_level").select("Detallado")
    app.selectbox(key="output_format").select("Narrativa")
    post.assert_not_called()
    app.button[0].click().run()
    assert not app.exception
    post.assert_called_once()
    assert post.call_args.args == (URL,)
    assert post.call_args.kwargs["json"] == {
        "description": DESCRIPTION,
        "project_type": "internal_tool",
        "detail_level": "detailed",
        "output_format": "narrative",
    }
    assert app.markdown[0].value == ESTIMATE
    assert "v1" in app.caption[-1].value
    app.run()
    assert app.markdown[0].value == ESTIMATE
    another_session = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not another_session.markdown
    post.assert_called_once()


@pytest.mark.parametrize("description", ["x" * 19, " " * 20])
def test_reject_invalid_description_locally(post, description):
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.text_area[0].set_value(description)
    app.button[0].click().run()
    assert not app.exception
    assert app.warning
    post.assert_not_called()


def test_retry_after_timeout_preserves_input(post, monkeypatch):
    monkeypatch.setenv("ESTIMATOR_API_BASE_URL", "http://backend:8000/")
    post.side_effect = httpx.ReadTimeout("simulated timeout")
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.text_area[0].set_value(DESCRIPTION)
    app.button[0].click().run()
    assert not app.exception
    assert app.error
    assert app.text_area[0].value == DESCRIPTION
    assert post.call_args.args == ("http://backend:8000/api/v1/estimate",)
    post.side_effect = None
    app.button[0].click().run()
    assert not app.error
    assert app.markdown[0].value == ESTIMATE
    assert post.call_count == 2


def test_incomplete_response_clears_previous_estimate(post):
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.text_area[0].set_value(DESCRIPTION)
    app.button[0].click().run()
    assert app.markdown[0].value == ESTIMATE
    post.return_value = httpx.Response(
        200, request=httpx.Request("POST", URL), json={"text": ESTIMATE}
    )
    app.text_area[0].set_value("Aplicación móvil para organizar visitas escolares al museo.")
    app.button[0].click().run()
    assert not app.exception
    assert app.error
    assert not app.markdown
