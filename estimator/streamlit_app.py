"""Chat de estimación de proyectos con el contexto CAG de la sesión 2."""

import streamlit as st
from pydantic import ValidationError

from app.schemas.estimation import EstimationRequest
from app.services import llm_service

st.set_page_config(page_title="Estimador de proyectos", page_icon="💬")
st.title("Estimador de proyectos")
st.caption("Pega la transcripción de la reunión. Después puedes pedir ajustes al presupuesto.")

if "messages" not in st.session_state:
    st.session_state.messages = []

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
        try:
            with output.container():
                estimate = st.write_stream(llm_service.stream_estimation([*history, user_message]))
        except llm_service.LLMServiceError as exc:
            output.error(f"{exc} Puedes volver a enviar tu mensaje.")
        else:
            history.extend([user_message, {"role": "assistant", "content": estimate}])
