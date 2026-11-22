from pathlib import Path

from dotenv import dotenv_values

from app.config import Settings

ROOT = Path(__file__).resolve().parents[1]


def test_estructura_del_taller():
    required = (
        "app/__init__.py",
        "app/config.py",
        "app/main.py",
        "app/routers/__init__.py",
        "app/routers/estimations.py",
        "app/services/__init__.py",
        "app/services/llm_service.py",
        "app/context/__init__.py",
        "app/context/examples.py",
        "app/schemas/estimation.py",
        ".env.example",
        ".gitignore",
        "README.md",
        "pyproject.toml",
        "uv.lock",
        "tests/fixtures/transcripcion_anonimizada_servicios_contables.json",
        "tests/fixtures/respuesta_contadoria_paso4.json",
    )
    missing = [name for name in required if not (ROOT / name).is_file()]
    assert not missing, missing


def test_plantilla_y_carga_de_clave(tmp_path, monkeypatch):
    names = (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "LLM_PROVIDER",
        "LLM_MODEL",
        "APP_ENV",
        "LOG_LEVEL",
    )
    assert dotenv_values(ROOT / ".env.example") == dict.fromkeys(names, "")
    for name in names:
        monkeypatch.delenv(name, raising=False)
    example = tmp_path / ".env"
    example.write_text("OPENAI_API_KEY=solo-prueba-local\n", encoding="utf-8")
    assert Settings(_env_file=example).OPENAI_API_KEY == "solo-prueba-local"
