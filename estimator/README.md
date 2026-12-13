# Sesión 4 · Del chat a la interfaz de producto

El estimador convierte una descripción y tres opciones en un presupuesto de software.
Streamlit envía el formulario a FastAPI. El servicio valida los datos, renderiza dos
mensajes con Jinja2 y devuelve el texto de la estimación y la versión del prompt.

[Enunciado del taller](https://training.lidr.co/posts/108229108) · [Punto de partida de la sesión 3](https://github.com/cmaxjara1971/ai-engineering/tree/2dba82c61500a89fbbc20cf43474db683fafb142/estimator)

## Instalar y ejecutar las pruebas

Se necesita [uv](https://docs.astral.sh/uv/) y Python 3.11. Desde la raíz del repositorio, en la rama `pre-session-04`, ejecuta estos comandos.

```sh
cd estimator
uv sync --locked --python 3.11
uv run --locked pytest -q
```

Las pruebas funcionan sin credenciales reales ni consumo de créditos.
La prueba de integración levanta Uvicorn y un servidor que reproduce una respuesta
guardada en dos puertos locales libres de `127.0.0.1`. Ambos se cierran al terminar.
GitHub Actions ejecuta la suite en cada push y pull request.

Para comprobar solo las plantillas, ejecuta la primera línea. Las dos siguientes
revisan el código y su formato.

```sh
uv run --locked pytest -q tests/test_prompts.py
uv run --locked ruff check app tests streamlit_app.py
uv run --locked ruff format --check app tests streamlit_app.py
```

## Levantar la API y el formulario

En la primera terminal, dentro de `estimator/`, configura el proveedor en el
entorno del proceso de FastAPI. Al arrancar, FastAPI comprueba que esté
presente la clave del proveedor elegido. Inyecta esa clave
desde el gestor de secretos. En este proyecto se usa la API REST de Infisical
con Universal Auth. El formulario solo necesita la dirección del servicio.

| Proveedor | `LLM_PROVIDER` | `LLM_MODEL` de ejemplo | Clave requerida |
| --- | --- | --- | --- |
| OpenAI (predeterminado) | `openai` | `gpt-4o-mini` | `OPENAI_API_KEY` |
| Anthropic | `anthropic` | `claude-haiku-4-5-20251001` | `ANTHROPIC_API_KEY` |

Con OpenAI, el modelo y el proveedor ya tienen los valores de la tabla.
Para Anthropic configura también ambos valores. Inicia el servicio.

```sh
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Abre [salud del servicio](http://127.0.0.1:8000/health) y comprueba que
`status` sea `healthy`. En [Swagger UI](http://127.0.0.1:8000/docs)
puedes inspeccionar el contrato y probar la operación directamente.

En una segunda terminal, también desde `estimator/`, levanta la interfaz.

```sh
uv run --locked streamlit run streamlit_app.py --server.address 127.0.0.1
```

Abre [el formulario](http://127.0.0.1:8501). Si la API escucha en otro puerto,
define `ESTIMATOR_API_BASE_URL` con su URL base, sin la ruta del endpoint.
Cada envío válido solicita una estimación al proveedor configurado.

## Ejemplo reproducible · Biblioteca Lumbre

Pega esta descripción ficticia, selecciona **Herramienta interna**, **Intermedio**
y **Tabla por fases**, y pulsa **Generar estimación**.

> Biblioteca Lumbre necesita un catálogo de libros con búsqueda por autor y exportación a CSV. Considerar 6 h de catálogo, 10 h de búsqueda y 4 h de exportación a 62,50 EUR/h.

El control aritmético es (6 + 10 + 4) × 62,50 = **1.250 EUR**. La captura
corresponde a una ejecución de Streamlit y FastAPI con una respuesta simulada
localmente. Con un modelo real, el texto puede variar.

![Formulario de Lumbre con las tres partidas, el total de 20 horas y la versión v1](docs/estimador-lumbre.png)

## Contrato de la API

`POST /api/v1/estimate` acepta JSON. Ejemplo de los cuatro campos obligatorios.

```json
{
  "description": "La biblioteca Lumbre necesita buscar libros por autor y exportar el catálogo a CSV.",
  "project_type": "internal_tool",
  "detail_level": "medium",
  "output_format": "phases_table"
}
```

| Campo | Valores admitidos |
| --- | --- |
| `description` | De 20 a 2.000 caracteres después de quitar espacios exteriores |
| `project_type` | `mobile_app`, `web_saas`, `internal_tool`, `data_pipeline` |
| `detail_level` | `summary`, `medium`, `detailed` |
| `output_format` | `phases_table`, `line_items`, `narrative` |

Ejemplo abreviado de respuesta HTTP 200. El presupuesto se entrega como texto libre.

```json
{
  "text": "Estimación de Biblioteca Lumbre. Desarrollo y pruebas en una semana.",
  "prompt_version": "v1"
}
```

FastAPI responde con **422** si faltan campos, la versión es desconocida o los
valores incumplen el contrato. Una respuesta vacía o truncada del proveedor o
un fallo de su API produce **502**. El formulario conserva los datos para reintentar.

## Plantillas y extensiones optativas

En [estimation/v1](app/prompts/estimation/v1/), `system.j2` define el rol,
el formato y el nivel de detalle. Incluye dos presupuestos de ejemplo mediante
`examples.j2`. La descripción se inserta en el bloque `project_description`
de `user.j2`. El [cargador](app/prompts/loader.py) usa `StrictUndefined` y
devuelve los mensajes por separado para OpenAI y Anthropic.

- **Versionado.** El formulario usa `v1`. En Swagger, prueba la misma entrada con
  `POST /api/v1/estimate?prompt_version=v2`. La [segunda versión](app/prompts/estimation/v2/system.j2)
  reutiliza las reglas de cálculo y pide abrir con inversión y plazo para una audiencia comercial.
- **Proyectos de referencia.** La API admite el campo opcional `reference_projects` con
  hasta cinco proyectos. Por ejemplo, agrega `"reference_projects": [{"name": "Videoteca", "description": "Exportar el catálogo a CSV", "hours": 12}]`
  al cuerpo de la petición. La plantilla recorre estas referencias en el mensaje de usuario.
- **Trazabilidad.** El evento `prompt_rendered` registra la versión y el hash SHA-256
  de los dos mensajes renderizados. Permite comparar dos ejecuciones sin registrar sus textos.

Las [pruebas de plantillas](tests/test_prompts.py) verifican la descripción literal,
los cambios de formato, los supuestos por fase, la ausencia de variables,
el cambio de versión, las referencias y la huella del contenido. Las
[pruebas del formulario](tests/test_form.py) comprueban el envío, el aislamiento de
sesiones y los reintentos. La [prueba HTTP](tests/test_contadoria_http.py) recorre
la ruta real hasta un simulador local del proveedor.
