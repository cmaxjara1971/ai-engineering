## L4 · 13/12/2026 · Estimador de proyectos

La prueba HTTP de la sesión 3 iniciaba Uvicorn con recarga automática. En Windows, el proceso hijo falló al recuperar el socket compartido y la prueba agotó el tiempo de espera antes de consultar el servicio. La prueba de la sesión 4 ejecuta Uvicorn con el mismo intérprete de Python que pytest y lo detiene al finalizar.

Para repetir la comprobación desde `estimator/`, ejecuta `uv run --locked pytest -q tests/test_contadoria_http.py` en un entorno que permita conexiones locales a `127.0.0.1`. El caso comprueba el estado del servicio, el contrato HTTP y los dos mensajes enviados al simulador. Una conexión bloqueada por el entorno también puede agotar el tiempo de espera aunque el servicio haya iniciado.

Evidencia de desarrollo (PRI-10) · [Prueba de integración](../../estimator/tests/test_contadoria_http.py) · [Ejecuciones de la rama](https://github.com/cmaxjara1971/ai-engineering/actions/workflows/estimator.yml?query=branch%3Apre-session-04).
