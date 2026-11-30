from collections.abc import Callable, Generator, Iterator
from contextlib import closing
from dataclasses import dataclass
from time import perf_counter

import structlog
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.context.examples import ESTIMATION_EXAMPLES, format_examples_for_prompt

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
    """Construct the system prompt with role definition and reference examples."""
    examples_text = format_examples_for_prompt(ESTIMATION_EXAMPLES)
    return (
        "You are a senior software consultant with 15+ years of experience in project "
        "estimation. Your task is to produce a detailed software project estimation based "
        "on a meeting transcription provided by the user.\n\n"
        "Below are reference estimations from previous projects. Use them as a guide for "
        "structure, level of detail, and realistic pricing. Adapt the content to match the "
        "specific project described in the transcription.\n\n"
        "Your output MUST follow this exact format:\n"
        "- Project title as an H2 heading\n"
        "- A task breakdown table with columns: Task, Hours, Cost (EUR)\n"
        "- Total hours\n"
        "- Total cost in EUR\n"
        "- Recommended team composition\n"
        "- Estimated duration in weeks\n\n"
        "Use a developer rate of approximately 62.50 EUR/hour (500 EUR/day) and a designer "
        "rate of approximately 50 EUR/hour (400 EUR/day). Provide realistic, well-justified "
        "numbers.\n\n"
        f"{examples_text}"
    )


def generate_estimation(transcription: str) -> dict:
    """Generate a software estimation from a meeting transcription using the configured LLM."""
    settings = get_settings()
    system_prompt = build_system_prompt()

    log.info("generating_estimation", provider=settings.LLM_PROVIDER, model=settings.LLM_MODEL)

    try:
        if settings.LLM_PROVIDER == "openai":
            return _call_openai(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": transcription},
                ],
            )
        else:
            return _call_anthropic(
                system=system_prompt,
                user_message=transcription,
            )
    except LLMServiceError:
        raise
    except Exception as exc:
        log.error("llm_call_failed", error=str(exc), provider=settings.LLM_PROVIDER)
        raise LLMServiceError(f"LLM call failed: {exc}") from exc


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


def _call_openai(messages: list[dict]) -> dict:
    """Send a chat completion request to the OpenAI API."""
    from openai import OpenAI

    settings = get_settings()
    client = OpenAI(api_key=settings.OPENAI_API_KEY)

    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        max_tokens=MAX_TOKENS,
    )

    usage = response.usage
    log.info(
        "llm_response_received",
        provider="openai",
        input_tokens=usage.prompt_tokens,
        output_tokens=usage.completion_tokens,
    )

    return {
        "estimation": response.choices[0].message.content,
        "model": response.model,
        "provider": "openai",
        "usage": {
            "input_tokens": usage.prompt_tokens,
            "output_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        },
    }


def _call_anthropic(system: str, user_message: str) -> dict:
    """Send a message request to the Anthropic API."""
    from anthropic import Anthropic

    settings = get_settings()
    client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    response = client.messages.create(
        model=settings.LLM_MODEL,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user_message}],
    )

    log.info(
        "llm_response_received",
        provider="anthropic",
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )

    return {
        "estimation": response.content[0].text,
        "model": response.model,
        "provider": "anthropic",
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
        },
    }
