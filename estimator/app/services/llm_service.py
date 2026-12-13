from collections.abc import Callable, Generator, Iterator
from contextlib import closing
from dataclasses import dataclass
from time import perf_counter

import structlog
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.context.examples import ESTIMATION_EXAMPLES, format_examples_for_prompt
from app.prompts.loader import environment

log = structlog.get_logger()

MAX_TOKENS = 4000


class LLMServiceError(Exception):
    """Raised when the LLM provider call fails."""


@dataclass
class StreamMetrics:
    """Metadata from a completed stream, with unreported values left unset."""

    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    elapsed_seconds: float = 0.0


def build_system_prompt() -> str:
    """Keep the streaming interface from session 3 available to existing callers."""
    return environment.get_template("chat/system.j2").render(
        examples=format_examples_for_prompt(ESTIMATION_EXAMPLES)
    )


def generate_estimation(system_prompt: str, user_message: str) -> str:
    """Send the two rendered messages through the configured provider."""
    settings = get_settings()
    log.info("generating_estimation", provider=settings.LLM_PROVIDER, model=settings.LLM_MODEL)
    try:
        if settings.LLM_PROVIDER == "openai":
            text = _call_openai(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
        else:
            text = _call_anthropic(system=system_prompt, user_message=user_message)
    except LLMServiceError:
        raise
    except Exception as exc:  # noqa: BLE001 — provider errors can contain credentials or user data.
        log.warning(
            "llm_call_failed", error_type=type(exc).__name__, provider=settings.LLM_PROVIDER
        )
        raise LLMServiceError("No se pudo obtener la estimación del proveedor.") from None

    if not text or not text.strip():
        raise LLMServiceError("El proveedor devolvió una respuesta vacía.")
    return text


def stream_estimation(
    messages: list[dict[str, str]],
    *,
    on_metrics: Callable[[StreamMetrics], None] | None = None,
) -> Iterator[str]:
    """Yield text and report metrics once the full response has been received."""
    try:
        settings = get_settings()
    except ValidationError:
        raise LLMServiceError(
            "Revisa el proveedor, el modelo y su clave en la configuración."
        ) from None

    system = build_system_prompt()
    metrics = StreamMetrics()
    started_at = perf_counter()
    try:
        if settings.LLM_PROVIDER == "openai":
            chunks = _stream_openai(settings, system, messages, metrics)
        else:
            chunks = _stream_anthropic(settings, system, messages, metrics)

        has_text = False
        with closing(chunks):
            for chunk in chunks:
                if chunk.strip():
                    has_text = True
                yield chunk
        if not has_text:
            raise LLMServiceError("El proveedor devolvió una respuesta vacía.")
    except LLMServiceError:
        raise
    except Exception as exc:  # noqa: BLE001 — provider errors may contain credentials or prompt text.
        log.warning("llm_stream_failed", error_type=type(exc).__name__)
        raise LLMServiceError("No se pudo completar la respuesta del modelo.") from None
    metrics.elapsed_seconds = perf_counter() - started_at
    if on_metrics is not None:
        on_metrics(metrics)


def _stream_openai(
    settings: Settings, system: str, messages: list[dict[str, str]], metrics: StreamMetrics
) -> Generator[str, None, None]:
    from openai import OpenAI

    with (
        OpenAI(api_key=settings.OPENAI_API_KEY) as client,
        client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "system", "content": system}, *messages],
            max_tokens=MAX_TOKENS,
            stream=True,
            stream_options={"include_usage": True},
        ) as stream,
    ):
        finish_reason = None
        for chunk in stream:
            if chunk.model:
                metrics.model = chunk.model
            if chunk.usage is not None:
                metrics.input_tokens = chunk.usage.prompt_tokens
                metrics.output_tokens = chunk.usage.completion_tokens
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            if choice.delta.content:
                yield choice.delta.content
            if choice.finish_reason is not None:
                finish_reason = choice.finish_reason
        if finish_reason != "stop":
            raise LLMServiceError("El modelo no completó la respuesta.")


def _stream_anthropic(
    settings: Settings, system: str, messages: list[dict[str, str]], metrics: StreamMetrics
) -> Generator[str, None, None]:
    from anthropic import Anthropic

    with (
        Anthropic(api_key=settings.ANTHROPIC_API_KEY) as client,
        client.messages.stream(
            model=settings.LLM_MODEL, system=system, messages=messages, max_tokens=MAX_TOKENS
        ) as stream,
    ):
        stop_reason = None
        for event in stream:
            if event.type == "text" and event.text:
                yield event.text
            elif event.type == "message_stop":
                message = event.message
                stop_reason = message.stop_reason
                metrics.model = message.model
                usage = message.usage
                metrics.input_tokens = (
                    usage.input_tokens
                    + (usage.cache_creation_input_tokens or 0)
                    + (usage.cache_read_input_tokens or 0)
                )
                metrics.output_tokens = usage.output_tokens
        if stop_reason not in {"end_turn", "stop_sequence"}:
            raise LLMServiceError("El modelo no completó la respuesta.")


def _call_openai(messages: list[dict[str, str]]) -> str:
    from openai import OpenAI

    settings = get_settings()
    with OpenAI(api_key=settings.OPENAI_API_KEY) as client:
        response = client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=messages,
            max_tokens=MAX_TOKENS,
        )

    if not response.choices or response.choices[0].finish_reason != "stop":
        raise LLMServiceError("El modelo no completó la respuesta.")
    if response.usage is not None:
        log.info(
            "llm_response_received",
            provider="openai",
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
        )
    return response.choices[0].message.content or ""


def _call_anthropic(system: str, user_message: str) -> str:
    from anthropic import Anthropic

    settings = get_settings()
    with Anthropic(api_key=settings.ANTHROPIC_API_KEY) as client:
        response = client.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user_message}],
        )

    if response.stop_reason not in {"end_turn", "stop_sequence"}:
        raise LLMServiceError("El modelo no completó la respuesta.")
    log.info(
        "llm_response_received",
        provider="anthropic",
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )
    return "".join(block.text for block in response.content if block.type == "text")
