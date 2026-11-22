from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


@pytest.fixture
def client(monkeypatch) -> Iterator[TestClient]:
    """Provide a FastAPI test client configured with the application."""
    monkeypatch.setenv("OPENAI_API_KEY", "solo-prueba-local")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
