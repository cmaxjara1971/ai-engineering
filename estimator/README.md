# Estimator CAG - Servicio de Estimacion de Software con IA

Servicio de estimacion de proyectos de software impulsado por IA, utilizando una arquitectura **Cache Augmented Generation (CAG)**.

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
