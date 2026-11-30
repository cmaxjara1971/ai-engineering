"""Chat de estimación de proyectos con el contexto CAG de la sesión 2."""

import streamlit as st
from pydantic import ValidationError

from app.context.examples import ESTIMATION_EXAMPLES, format_examples_for_prompt
from app.schemas.estimation import EstimationRequest
from app.services import llm_service


def show_metrics(slot, metrics: llm_service.StreamMetrics | None) -> None:
    with slot.container():
        if metrics is None:
            st.caption("Envía una transcripción para ver las métricas.")
            return
        st.metric("Modelo", metrics.model or "No disponible")
        st.metric(
            "Tokens de entrada",
            metrics.input_tokens if metrics.input_tokens is not None else "No disponible",
        )
        st.metric(
            "Tokens de salida",
            metrics.output_tokens if metrics.output_tokens is not None else "No disponible",
        )
        st.metric("Tiempo de respuesta", f"{metrics.elapsed_seconds:.2f} s")


st.set_page_config(page_title="Estimador de proyectos", page_icon="💬")
st.title("Estimador de proyectos")
st.caption("Pega la transcripción de la reunión. Después puedes pedir ajustes al presupuesto.")

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.header("Contexto y métricas")
    with st.expander("Prompt de sistema activo"):
        st.code(llm_service.build_system_prompt(), language=None, wrap_lines=True)
    with st.expander("Ejemplos CAG"):
        st.code(format_examples_for_prompt(ESTIMATION_EXAMPLES), language=None, wrap_lines=True)
    st.subheader("Última respuesta completada")
    metrics_slot = st.empty()
show_metrics(metrics_slot, st.session_state.get("last_metrics"))

history = st.session_state.messages
for message in history:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Pega la transcripción o escribe un ajuste…", key="estimation_input")
if prompt and prompt.strip():
    prompt = prompt.strip()
    if not history:
        try:
            EstimationRequest(transcription=prompt)
        except ValidationError:
            st.warning("La primera transcripción debe tener al menos 50 caracteres.")
            st.stop()

    user_message = {"role": "user", "content": prompt}
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        output = st.empty()
        completed_metrics = []
        try:
            with output.container():
                estimate = st.write_stream(
                    llm_service.stream_estimation(
                        [*history, user_message], on_metrics=completed_metrics.append
                    )
                )
        except llm_service.LLMServiceError as exc:
            output.error(f"{exc} Puedes volver a enviar tu mensaje.")
        else:
            history.extend([user_message, {"role": "assistant", "content": estimate}])
            (metrics,) = completed_metrics
            st.session_state.last_metrics = metrics
            show_metrics(metrics_slot, metrics)
