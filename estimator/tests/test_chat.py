"""Comprueba la conversación del estimador sin credenciales ni llamadas a un proveedor."""

from copy import deepcopy
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.services import llm_service

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"
TRANSCRIPCION = (
    "Reunión ficticia. El equipo necesita un catálogo web de cuatro páginas "
    "y un formulario para recibir solicitudes de demostración."
)
SEGUIMIENTO = "Conserva el catálogo y añade un buscador por categoría."
RESPUESTA = "Catálogo web\n\nDesarrollo: 16 horas."


def conversacion_visible(app):
    return [(mensaje.name, mensaje.markdown[0].value) for mensaje in app.chat_message]


def test_chat_preserva_contexto_y_aisla_las_sesiones(monkeypatch):
    llamadas = []
    respuestas = iter(
        [
            ("Catálogo", " web", "\n\n", "Desarrollo:", " 16 horas."),
            ("Buscador:", " 4 horas adicionales."),
            ("Estimación independiente.",),
        ]
    )

    def generar(mensajes, *, on_metrics):
        llamadas.append(deepcopy(mensajes))
        yield from next(respuestas)
        on_metrics(llm_service.StreamMetrics("modelo-prueba", 31 + len(llamadas), 8, 0.25))

    monkeypatch.setattr(llm_service, "stream_estimation", generar)
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    assert not llamadas
    assert not app.sidebar.metric
    assert app.sidebar.code[0].value == llm_service.build_system_prompt().rstrip("\n")
    assert app.sidebar.code[1].value == llm_service.format_examples_for_prompt(
        llm_service.ESTIMATION_EXAMPLES
    ).rstrip("\n")
    app.chat_input[0].set_value(TRANSCRIPCION).run()
    pregunta = {"role": "user", "content": TRANSCRIPCION}
    primera_pareja = [pregunta, {"role": "assistant", "content": RESPUESTA}]
    assert not app.exception
    assert llamadas == [[pregunta]]
    assert app.session_state["messages"] == primera_pareja
    assert {m.label: m.value for m in app.sidebar.metric} == {
        "Modelo": "modelo-prueba",
        "Tokens de entrada": "32",
        "Tokens de salida": "8",
        "Tiempo de respuesta": "0.25 s",
    }

    app.chat_input[0].set_value(SEGUIMIENTO).run()
    seguimiento = {"role": "user", "content": SEGUIMIENTO}
    respuesta = {"role": "assistant", "content": "Buscador: 4 horas adicionales."}
    historial = [*primera_pareja, seguimiento, respuesta]
    app.run()
    assert not app.exception
    assert llamadas == [[pregunta], [*primera_pareja, seguimiento]]
    assert app.session_state["messages"] == historial
    assert app.sidebar.metric[1].value == "33"
    assert conversacion_visible(app) == [(m["role"], m["content"]) for m in historial]

    otra = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not otra.exception
    assert not otra.chat_message
    assert not otra.sidebar.metric
    otro_pedido = "Reunión ficticia para estimar una aplicación de reservas de un teatro."
    otra.chat_input[0].set_value(otro_pedido).run()
    assert not otra.exception
    assert llamadas[2:] == [[{"role": "user", "content": otro_pedido}]]
    assert app.session_state["messages"] == historial


def test_stream_interrumpido_conserva_solo_los_turnos_confirmados(monkeypatch):
    llamadas = []

    def generar(mensajes, *, on_metrics):
        llamadas.append(deepcopy(mensajes))
        if len(llamadas) == 1:
            yield RESPUESTA
            on_metrics(llm_service.StreamMetrics("modelo-prueba", None, 0, 0.25))
        else:
            yield "Presupuesto incompleto"
            raise llm_service.LLMServiceError("Interrupción simulada del proveedor")

    monkeypatch.setattr(llm_service, "stream_estimation", generar)
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.chat_input[0].set_value(TRANSCRIPCION).run()
    historial = [
        {"role": "user", "content": TRANSCRIPCION},
        {"role": "assistant", "content": RESPUESTA},
    ]
    app.chat_input[0].set_value(SEGUIMIENTO).run()
    assert not app.exception
    assert app.error or app.warning
    assert app.session_state["messages"] == historial
    assert app.sidebar.metric[1].value == "No disponible"
    assert app.sidebar.metric[2].value == "0"

    app.run()
    assert not app.exception
    assert len(llamadas) == 2
    assert conversacion_visible(app) == [(m["role"], m["content"]) for m in historial]
