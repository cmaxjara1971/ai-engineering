"""Comprueba el contrato de streaming de los SDK con respuestas HTTP sintéticas."""

import json
from functools import partial

import anthropic
import httpx
import httpx2
import openai
import pytest

from app.config import Settings
from app.services import llm_service


def sse(datos, evento=None):
    nombre = f"event: {evento}\n" if evento else ""
    return f"{nombre}data: {json.dumps(datos, ensure_ascii=False)}\n\n".encode()


def openai_chunk(texto, motivo=None):
    return sse(
        {
            "id": "chat-1",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "modelo-real",
            "choices": [{"index": 0, "delta": {"content": texto}, "finish_reason": motivo}],
        }
    )


def anthropic_event(tipo, **campos):
    return sse({"type": tipo, **campos}, tipo)


def fragmentos_http(proveedor, final):
    if proveedor == "openai":
        yield openai_chunk("Estimación: ")
        yield openai_chunk("12 h\n")
        if final != "sin_fin":
            yield openai_chunk(None, "length" if final == "truncado" else "stop")
            if final != "sin_uso":
                yield sse(
                    {
                        "id": "chat-1",
                        "object": "chat.completion.chunk",
                        "created": 1,
                        "model": "modelo-real",
                        "choices": [],
                        "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
                    }
                )
            yield b"data: [DONE]\n\n"
    else:
        yield anthropic_event(
            "message_start",
            message={
                "id": "msg-1",
                "role": "assistant",
                "type": "message",
                "model": "modelo-real",
                "content": [],
                "usage": {"input_tokens": 3, "output_tokens": 0},
                "stop_reason": None,
                "stop_sequence": None,
            },
        )
        yield anthropic_event(
            "content_block_start", index=0, content_block={"type": "text", "text": ""}
        )
        for texto in ("Estimación: ", "12 h\n"):
            yield anthropic_event(
                "content_block_delta", index=0, delta={"type": "text_delta", "text": texto}
            )
        yield anthropic_event("content_block_stop", index=0)
        if final != "sin_fin":
            motivo = "max_tokens" if final == "truncado" else "end_turn"
            yield anthropic_event(
                "message_delta", delta={"stop_reason": motivo}, usage={"output_tokens": 4}
            )
            yield anthropic_event("message_stop")


@pytest.mark.parametrize(
    ("proveedor", "final"),
    [
        (proveedor, final)
        for proveedor in ("openai", "anthropic")
        for final in ("completo", "truncado", "sin_fin", "cancelado")
    ]
    + [("openai", "sin_uso")],
)
def test_stream_del_sdk(monkeypatch, proveedor, final):
    historial = [
        {"role": "user", "content": "Estima un sitio web."},
        {"role": "assistant", "content": "Propuesta inicial."},
        {"role": "user", "content": "Incluye un buscador."},
    ]
    consumidos = []

    def emitir():
        for fragmento in fragmentos_http(proveedor, final):
            consumidos.append(fragmento)
            yield fragmento

    # Las versiones fijadas usan httpx para OpenAI y httpx2 para Anthropic.
    transporte = httpx if proveedor == "openai" else httpx2
    respuesta = transporte.Response(
        200, headers={"content-type": "text/event-stream"}, content=emitir()
    )

    def responder(request):
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert payload["model"] == "prueba" and payload["max_tokens"] == llm_service.MAX_TOKENS
        system = llm_service.build_system_prompt()
        if proveedor == "openai":
            assert payload["messages"] == [{"role": "system", "content": system}, *historial]
            assert payload["stream_options"] == {"include_usage": True}
        else:
            assert payload["system"] == system and payload["messages"] == historial
        return respuesta

    http = transporte.Client(transport=transporte.MockTransport(responder))
    modulo, clase = (openai, "OpenAI") if proveedor == "openai" else (anthropic, "Anthropic")
    monkeypatch.setattr(modulo, clase, partial(getattr(modulo, clase), http_client=http))
    ajustes = Settings(
        _env_file=None,
        LLM_PROVIDER=proveedor,
        LLM_MODEL="prueba",
        OPENAI_API_KEY="prueba",
        ANTHROPIC_API_KEY="prueba",
    )
    monkeypatch.setattr(llm_service, "get_settings", lambda: ajustes)

    metricas = []
    stream = llm_service.stream_estimation(historial, on_metrics=metricas.append)
    assert next(stream) == "Estimación: "
    assert not metricas
    assert not any(b"12 h" in fragmento for fragmento in consumidos)
    if final == "cancelado":
        stream.close()
    else:
        assert next(stream) == "12 h\n"
        if final in {"completo", "sin_uso"}:
            assert list(stream) == []
        else:
            with pytest.raises(llm_service.LLMServiceError):
                next(stream)
    assert respuesta.is_closed and http.is_closed
    if final in {"completo", "sin_uso"}:
        (resultado,) = metricas
        assert resultado.model == "modelo-real"
        assert resultado.input_tokens == (None if final == "sin_uso" else 3)
        assert resultado.output_tokens == (None if final == "sin_uso" else 4)
        assert resultado.elapsed_seconds >= 0
    else:
        assert not metricas
