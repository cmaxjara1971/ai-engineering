"""Formulario de estimación de proyectos de software."""

import os

import httpx
import streamlit as st
from pydantic import ValidationError

from app.schemas.estimation import (
    DetailLevel,
    EstimationRequest,
    EstimationResponse,
    OutputFormat,
    ProjectType,
)

API_BASE_URL = os.getenv("ESTIMATOR_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
PROJECT_TYPES = {
    "Aplicación web (SaaS)": ProjectType.WEB_SAAS,
    "Aplicación móvil": ProjectType.MOBILE_APP,
    "Herramienta interna": ProjectType.INTERNAL_TOOL,
    "Procesamiento de datos": ProjectType.DATA_PIPELINE,
}
DETAIL_LEVELS = {
    "Intermedio": DetailLevel.MEDIUM,
    "Resumen": DetailLevel.SUMMARY,
    "Detallado": DetailLevel.DETAILED,
}
OUTPUT_FORMATS = {
    "Tabla por fases": OutputFormat.PHASES_TABLE,
    "Desglose por partidas": OutputFormat.LINE_ITEMS,
    "Narrativa": OutputFormat.NARRATIVE,
}


def request_estimate(request: EstimationRequest) -> EstimationResponse:
    response = httpx.post(
        f"{API_BASE_URL}/api/v1/estimate",
        json=request.model_dump(mode="json", exclude_none=True),
        timeout=httpx.Timeout(90, connect=5),
    )
    response.raise_for_status()
    return EstimationResponse.model_validate_json(response.content)


st.set_page_config(page_title="Estimador de proyectos")
st.title("Estimador de proyectos")
with st.form("estimate"):
    description = st.text_area(
        "Descripción del proyecto",
        placeholder="¿Quiénes lo usarán? ¿Qué tareas necesitan realizar? ¿Con qué sistemas se integra?",
        max_chars=2000,
        height=160,
        help="Escribe entre 20 y 2.000 caracteres.",
    )
    project, detail, output = st.columns(3)
    project_type = project.selectbox("Tipo de proyecto", list(PROJECT_TYPES), key="project_type")
    detail_level = detail.selectbox("Nivel de detalle", list(DETAIL_LEVELS), key="detail_level")
    output_format = output.selectbox("Formato de salida", list(OUTPUT_FORMATS), key="output_format")
    submitted = st.form_submit_button("Generar estimación", type="primary")

if submitted:
    st.session_state.pop("estimate_result", None)
    try:
        request = EstimationRequest(
            description=description.strip(),
            project_type=PROJECT_TYPES[project_type],
            detail_level=DETAIL_LEVELS[detail_level],
            output_format=OUTPUT_FORMATS[output_format],
        )
    except ValidationError:
        st.warning("La descripción debe tener entre 20 y 2.000 caracteres.")
        st.stop()

    try:
        with st.spinner("Generando la estimación…"):
            st.session_state.estimate_result = request_estimate(request)
    except httpx.TimeoutException:
        st.error("El servicio tardó demasiado en responder. Puedes volver a intentarlo.")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 422:
            st.error("Revisa la descripción y las opciones del proyecto antes de volver a enviar.")
        else:
            st.error("El servicio tuvo un problema al generar la estimación. Inténtalo de nuevo.")
    except (httpx.RequestError, httpx.InvalidURL):
        st.error("No se pudo conectar al estimador. Revisa la dirección y el estado del servicio.")
    except ValidationError:
        st.error("El servicio devolvió una respuesta incompleta. Inténtalo de nuevo.")

if "estimate_result" in st.session_state:
    result = st.session_state.estimate_result
    st.subheader("Estimación del proyecto")
    st.markdown(result.text)
    st.caption(f"Versión del prompt · {result.prompt_version}")
