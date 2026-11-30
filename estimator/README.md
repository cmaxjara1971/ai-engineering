# Estimator CAG - Servicio de Estimacion de Software con IA

Servicio de estimacion de proyectos de software impulsado por IA, utilizando una arquitectura **Cache Augmented Generation (CAG)**.

## Sesión 3 · Chat, historial, streaming y panel de diagnóstico

Desde la carpeta `estimator/`, configura el proveedor como en la sesión 2.
Con la clave en el archivo local `.env`, ejecuta:

```powershell
uv sync --locked --link-mode copy
uv run --locked streamlit run streamlit_app.py
```

Si guardas la clave en Infisical, inicia el chat con
`infisical run --env=dev --path=/ -- uv run --locked streamlit run streamlit_app.py`.
Abre la dirección local que muestra Streamlit. El chat llama al servicio de
estimación con el mismo prompt y los mismos ejemplos CAG que la API. Cada
sesión conserva sus turnos completos y los envía en orden en las consultas
de seguimiento.

**Transcripción de prueba (ficticia).** «Reunión del proyecto Lumbre. Queremos
un catálogo interno de libros. Acordamos tres partidas cerradas: listado de
libros (6 horas), buscador por autor (10 horas) y exportación CSV (4 horas).
Una persona de desarrollo a 62,50 EUR/hora. Sin otras partidas. Presenta las
horas y el coste por partida y los totales en español».

**Segundo turno.** «Retira la exportación CSV. Mantén el nombre del proyecto,
las horas y la tarifa de las otras dos partidas. Recalcula el total en euros».

Observa que la estimación se escribe por partes. Los totales de control son
20 horas y 1.250 EUR para el primer alcance, y 16 horas y 1.000 EUR tras
el ajuste. Ambos intercambios deben permanecer visibles en el chat.
Para repetir las pruebas automáticas con respuestas simuladas y sin claves
reales, ejecuta `uv run --locked pytest -q`.

**Comprobación del 29 de noviembre de 2026.** En el navegador, un proveedor
local de prueba permitió observar el título del presupuesto mientras todavía
se esperaba el total y comprobar los cuatro mensajes tras el ajuste. En
una comprobación adicional con `gpt-4o-mini`, el seguimiento partió del
presupuesto de control de 20 horas y 1.250 EUR. El modelo conservó el nombre
Lumbre y devolvió 6 h / 375 EUR por el listado y 10 h / 625 EUR por el
buscador. Llegaron 150 fragmentos: el primero a los 1,14 s y el último turno
terminó a los 3,08 s. Son los tiempos observados en esa consulta.

### Nivel 3 · Inspeccionar la última respuesta completada

En la barra lateral, abre **Prompt de sistema activo** y **Ejemplos CAG** para
ver en modo de solo lectura las instrucciones y los ejemplos que se envían al
modelo. Después de recibir una estimación, el panel muestra el modelo devuelto
por el proveedor, los tokens de entrada y salida y el tiempo hasta completar
el streaming. Los tokens de entrada abarcan el contexto completo de la llamada,
incluido el historial cuando lo hay. El panel se actualiza al finalizar cada
respuesta. Si el flujo se interrumpe, el chat muestra el error y el panel sigue
identificando la última respuesta completada en esa sesión.

### Método reutilizable para Codex, Claude Code y Grok

1. **Traducir el enunciado en criterios observables.** Define qué debe ver quien
   usa el chat y qué debe ocurrir si el proveedor entrega un flujo incompleto.
   Usa el [enunciado del taller de LIDR](https://training.lidr.co/posts/ai-engineering-202611-%E2%9C%8D%EF%B8%8F-ejercicio-wrapper-de-interfaz-conversacional-%F0%9F%94%B4)
   para fijar el alcance de la entrega.
2. **Reutilizar el contexto y aislar las API de proveedores.** La vista toma el
   prompt y los ejemplos de los mismos constructores que el estimador.
   Cada adaptador interpreta sus eventos y entrega texto incremental y
   métricas con un formato común. La interfaz conserva el estado por sesión.
3. **Medir en el punto donde ocurre el trabajo.** Usa el modelo y los tokens
   informados en el mismo flujo. Mide el tiempo total con un reloj monotónico
   y muestra «No disponible» cuando el proveedor omite el conteo. La
   instrumentación no hace una segunda llamada ni expone credenciales.
4. **Probar el comportamiento y conservar la evidencia.** Simula los eventos
   HTTP de ambos SDK y comprueba el panel con el cliente de pruebas de
   Streamlit. Incluye flujos completos, truncados, interrumpidos y sin
   métricas de tokens. Ejecuta `uv run --locked pytest -q` y vincula el
   commit exacto con la ejecución de CI correspondiente.

## Que es CAG y por que lo usamos

CAG (Cache Augmented Generation) es un patron de arquitectura donde el contexto relevante se inyecta directamente en el prompt del LLM como texto estatico. En esta fase del proyecto, las estimaciones de referencia se incluyen como ejemplos dentro del prompt del sistema, sin necesidad de una base de datos vectorial ni busqueda semantica.

Este enfoque es ideal para empezar porque:
- Es simple de implementar y depurar
- No requiere infraestructura adicional (ni embeddings, ni vector stores)
- Funciona bien cuando el volumen de contexto es manejable (pocos ejemplos)

En modulos posteriores del master, este servicio evolucionara a una arquitectura **RAG** (Retrieval Augmented Generation) con base de datos vectorial para manejar un volumen mayor de ejemplos.

## Requisitos previos

- **Docker** y **Docker Compose** instalados
- Una **API key** de OpenAI o Anthropic
- Python **NO** es necesario localmente — todo se ejecuta dentro del contenedor

## Inicio rapido con Docker (recomendado)

1. Clonar el repositorio y entrar al directorio:
   ```bash
   cd estimator
   ```

2. Copiar el archivo de variables de entorno y configurar las API keys:
   ```bash
   cp .env.example .env
   # Completar los ajustes descritos abajo y la clave del proveedor elegido.
   ```

3. Construir y levantar el servicio:
   ```bash
   docker compose up --build
   ```

4. El servicio estara disponible en `http://localhost:8000`

## Alternativa: ejecucion local sin Docker

Desde `estimator/`, usa Python 3.11 o superior y uv. Al copiar la plantilla vacía,
completa los cuatro ajustes de desarrollo con estos valores:

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
APP_ENV=development
LOG_LEVEL=DEBUG
```

En el ejercicio usamos Infisical para inyectar las claves. Con la carpeta vinculada
al proyecto y la sesión de Infisical iniciada, el arranque en PowerShell es:

```powershell
uv sync --locked
infisical run --env=dev --path=/ -- uv run uvicorn app.main:app --reload
```

Este comando inicia la aplicación habitual. El botón de envío en Swagger y el
ejemplo de curl de abajo usan el proveedor configurado. Para el ensayo de
ContadorIA con la respuesta guardada, usa los comandos de la sección siguiente.
Para la alternativa con la clave del proveedor en el archivo local `.env`:

```bash
uv sync
# Configurar .env con tus API keys
uv run uvicorn app.main:app --reload
```

## Probar el servicio

### Repetir el Paso 7 de ContadorIA sin coste de modelo

Desde `estimator/`, los mismos controles que utiliza el workflow se ejecutan así:

```sh
uv sync --locked --python 3.11
uv run --locked pytest -v
```

Para ver únicamente el intercambio HTTP y sus registros, ejecuta
`uv run --locked pytest -v -s tests/test_contadoria_http.py`. La prueba arranca
Uvicorn con recarga en un puerto local libre y envía la
[transcripción anonimizada](tests/fixtures/transcripcion_anonimizada_servicios_contables.json)
por HTTP. El SDK usa una clave ficticia y se conecta a otro puerto local que
reproduce la [respuesta del Paso 4](tests/fixtures/respuesta_contadoria_paso4.json).
La prueba comprueba salud, Swagger, el contrato publicado, la transcripción y los
ejemplos recibidos por el simulador, y la igualdad de toda la respuesta JSON.
Al finalizar cierra ambos servidores de prueba. No requiere cuenta de OpenAI ni de Infisical.

El [workflow de GitHub Actions](../.github/workflows/estimator.yml) también valida
la estructura de carpetas y archivos, la plantilla y la lectura de una clave ficticia
desde un archivo temporal. Las pruebas locales funcionan sin guardar claves reales.
Los 1.905 tokens del archivo corresponden al Paso 4. Las once partidas suman 208 horas
y 13.000 EUR, aunque el modelo escribió 288 horas y 18.000 EUR en sus totales.

### Enviar una petición al proveedor configurado

```bash
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "transcription": "The client wants to build a mobile app for managing restaurant reservations. They need user registration, a restaurant search with filters by cuisine and location, a real-time reservation system with availability checking, push notifications for reservation confirmations and reminders, and an admin panel for restaurant owners to manage their listings and view analytics."
  }'
```

## Estructura del proyecto

```
estimator/
├── app/
│   ├── main.py            # Aplicacion FastAPI, health check, CORS
│   ├── config.py           # Configuracion con Pydantic Settings
│   ├── routers/
│   │   └── estimations.py  # Endpoint POST /api/v1/estimate
│   ├── services/
│   │   └── llm_service.py  # Logica de negocio, llamadas al LLM
│   ├── schemas/
│   │   └── estimation.py   # Modelos Pydantic (request/response)
│   └── context/
│       └── examples.py     # Ejemplos de estimacion (contexto CAG)
├── tests/
│   └── test_health.py      # Tests basicos
├── Dockerfile              # Build multi-stage con uv
├── docker-compose.yml      # Configuracion para desarrollo local
└── pyproject.toml          # Dependencias y configuracion
```

## Documentacion interactiva

Con el servicio corriendo, accede a la documentacion Swagger UI en:

- **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

> Este proyecto forma parte del **Master en AI Engineering** y servira como base para evolucionar hacia una arquitectura RAG con base de datos vectorial en modulos posteriores.
