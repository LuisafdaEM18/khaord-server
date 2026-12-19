# khaord-server

**KHAORD — Chaos into Creation.** Servidor de la plataforma que convierte ideas en lenguaje natural en aplicaciones web mediante agentes de IA que colaboran entre sí.

Este repositorio contiene la API, la orquestación de agentes y la persistencia. El cliente web vive en [Khaord](https://github.com/LuisafdaEM18/Khaord).

## Alcance del MVP

1. El usuario se registra e inicia sesión.
2. Crea un proyecto y describe la aplicación que quiere construir.
3. El **agente de requisitos** analiza la idea y, si falta información, hace preguntas.
4. El usuario revisa los requisitos y los **aprueba, edita o rechaza**.
5. Todo queda guardado para poder pausar y retomar el proceso.

El **agente de investigación** busca productos parecidos, tecnologías y riesgos cuando los requisitos ya están aprobados. El **agente de arquitectura** toma esos requisitos y el informe, y deja el plano (pantallas, datos y API) que el siguiente agente programará. El **agente de desarrollo** convierte ese plano en el código de una app pequeña, archivo por archivo y en segundo plano, y lo entrega como `.zip`. El **agente de QA** revisa el código terminado y le devuelve a Desarrollo solo lo que hay que corregir. Todos viven en `infrastructure/ollama/agents` y usan el puerto `LanguageModel`; cada uno elige en `.env` si su modelo corre en Groq (plan gratis) o en el Ollama local.

## Stack

| Tecnología | Uso |
| --- | --- |
| Python + FastAPI | API REST y eventos en tiempo real (SSE) |
| LangGraph | Orquestación del flujo de agentes, pausas y reanudación |
| Ollama | Ejecución local de los modelos de IA |
| PostgreSQL | Usuarios, proyectos, requisitos y estado de los flujos |
| Pydantic | Validación de datos y salida estructurada del agente |
| Pytest | Pruebas automatizadas |

## Arquitectura

El código sigue **arquitectura limpia**: las dependencias siempre apuntan hacia `domain`.

```text
api  ──▶  application  ──▶  domain
               ▲              ▲
               └── infrastructure
```

```text
src/khaord/
├── config.py
├── main.py                 # app y GET /health
├── domain/                 # entidades y reglas, Python puro
├── application/            # casos de uso (auth, projects) y puertos
├── infrastructure/
│   ├── security.py         # bcrypt y JWT
│   ├── db/                 # PostgreSQL: modelos y repositorios
│   ├── llm/                # cliente compatible con OpenAI: Groq y Ollama; un modelo por agente
│   ├── search/             # búsqueda web (Tavily) para el agente de investigación
│   ├── agents/prompts/     # instrucciones de cada agente
│   └── ollama/
│       ├── client.py       # cliente nativo de Ollama (/health)
│       └── agents/         # un módulo por agente; heredan de Agent
└── api/                    # routers y composición (deps.py)
```

Cada agente nuevo es una clase en `infrastructure/ollama/agents` con `name` y un método que llama a `complete`. Al definirse queda en el registro `AGENTS`. El puerto `LanguageModel` es lo único que deben usar.

### Modelo de cada agente

Cada agente tiene su bloque en `.env`: dónde corre (`groq` u `ollama`) y qué modelo usa. Arquitectura y Desarrollo aceptan además `deepseek`, que se cobra, y Desarrollo y QA usan `gemini` (Google AI Studio, gratis). Cambiar un agente a local es cambiar esas dos líneas, sin tocar código.

| Agente | Variables | Valor por defecto |
| --- | --- | --- |
| Requisitos | `REQUIREMENTS_PROVIDER`, `REQUIREMENTS_MODEL` | `groq`, `openai/gpt-oss-120b` |
| Investigación | `RESEARCH_PROVIDER`, `RESEARCH_MODEL` | `groq`, `openai/gpt-oss-120b` |
| Arquitectura | `ARCHITECTURE_PROVIDER`, `ARCHITECTURE_MODEL` | `groq`, `qwen/qwen3.8-27b` |
| Desarrollo | `DEVELOPMENT_PROVIDER`, `DEVELOPMENT_MODEL` | `gemini`, `gemini-3.5-flash-lite` |
| Desarrollo (respaldo) | `DEVELOPMENT_FALLBACK_PROVIDER`, `DEVELOPMENT_FALLBACK_MODEL` | `groq`, `openai/gpt-oss-20b` (`none` lo apaga) |
| QA | `QA_PROVIDER`, `QA_MODEL` | `gemini`, `gemini-3.8-flash` |
| QA (respaldo) | `QA_FALLBACK_PROVIDER`, `QA_FALLBACK_MODEL` | `groq`, `openai/gpt-oss-120b` (`none` lo apaga) |

Para pasar un agente al Ollama local, sin costo y sin cupo: `ARCHITECTURE_PROVIDER=ollama` y `ARCHITECTURE_MODEL=gemma2:9b` (necesita unos 8 GB de RAM libres). Un modelo local de ese tamaño se deja detalles del informe; Groq gratis aguanta el plano mejor.

El plan gratis de Groq da 200.000 tokens al día **por modelo**, con la misma `GROQ_API_KEY`. Requisitos e Investigación comparten `openai/gpt-oss-120b`, que también es el respaldo de QA. Arquitectura usa `qwen/qwen3.8-27b` para tener su propio cupo. Los tres aceptan JSON estricto. Si el cupo del día se acaba, el agente responde que no está disponible hasta que se reinicie.

### Búsqueda web del agente de investigación

El agente hace tres búsquedas en [Tavily](https://tavily.com) (productos parecidos, tecnologías y riesgos) y luego **una sola** llamada al modelo para escribir el informe. Cada investigación gasta 3 de los 1.000 créditos gratis del mes y unos 3.000 tokens de Groq. Solo se guardan como fuentes los enlaces que devolvió la búsqueda; un enlace que el modelo escriba sin haberlo encontrado se descarta.

Sin `TAVILY_API_KEY`, el informe se genera igual pero sin buscar, sin enlaces y con `searched_web: false`.

### Agente de desarrollo

Escribe mucho texto, así que corre en Gemini 3.5 Flash-Lite: su plan gratis deja generar cientos de miles de tokens por minuto, cuando Groq gratis da 8.000. Si Gemini no responde o se acabó su cupo, ese mismo paso se repite en Groq `openai/gpt-oss-20b`, que tiene su propio cupo; si fallan los dos, espera 30 segundos y lo intenta otra vez, hasta tres veces. Cada archivo guarda qué modelo lo escribió.

1. Con la idea, los requisitos y el último plano de arquitectura, decide la lista de archivos (de 6 a 14) y los comandos para ejecutar la app.
2. Escribe cada archivo en una llamada aparte, leyendo el contenido de los archivos de los que depende, para que los `import` encajen.
3. Agrega un `README.md` con el resumen y los pasos, sin gastar otra llamada.

`POST /projects/{id}/development` responde enseguida (`202`) y el trabajo sigue en segundo plano; el cliente consulta `GET` cada pocos segundos para ver cuántos archivos van. Una app pequeña tarda menos de un minuto. Si el servidor se reinicia a mitad, esa versión queda como fallida a los 15 minutos y se puede pedir otra. En el plan gratis, Google puede usar lo que se le envía para mejorar sus modelos: no pongas datos sensibles en las ideas de prueba.

> Se descartó `browser_search` de Groq: abre páginas completas y una sola investigación gastaba los 200.000 tokens del día. La búsqueda con Google de Gemini no tiene plan gratis para cuentas nuevas.

| Capa | Responsabilidad | No debe importar |
| --- | --- | --- |
| `domain` | Qué es un usuario, un proyecto, una ejecución, un requisito | FastAPI, SQLAlchemy, LangGraph |
| `application` | Qué puede hacer el usuario (casos de uso) | FastAPI, SQLAlchemy, LangGraph |
| `infrastructure` | Con qué tecnología se hace | `api` |
| `api` | Cómo llega la petición HTTP | Los routers no importan `infrastructure`. `deps.py` y `main.py` componen los adaptadores |

## Requisitos previos

- Python 3.11 o superior
- Docker, para levantar PostgreSQL

- Una clave gratuita de Groq para requisitos, investigación y arquitectura. Cada persona crea la suya en [console.groq.com](https://console.groq.com) (**API Keys → Create API Key**) y la pone en su `.env` como `GROQ_API_KEY`. No se sube al repositorio. El plan gratis no pide tarjeta.
- Una clave gratuita de Tavily para la búsqueda web del agente de investigación, sin tarjeta. Cada persona crea la suya en [app.tavily.com](https://app.tavily.com) y la pone en su `.env` como `TAVILY_API_KEY`.
- Una clave gratuita de Google AI Studio para el agente de desarrollo, sin tarjeta. Cada persona crea la suya en [aistudio.google.com](https://aistudio.google.com) (**Get API key → Create API key**) y la pone en su `.env` como `GEMINI_API_KEY`. Sin ella, Desarrollo usa directamente el respaldo de Groq.

Ollama solo hace falta para los agentes configurados en local. La API de usuarios y proyectos arranca igual sin clave ni Ollama; los endpoints de requisitos responden `503` hasta que el modelo esté disponible.

## Puesta en marcha

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
docker compose up -d
alembic upgrade head
uvicorn khaord.main:app --reload --host 0.0.0.0 --port 8000
```

`alembic upgrade head` crea o pone al día las tablas. El servidor ya no las crea solo al arrancar.

## Migraciones de base de datos

El esquema cambia por migraciones de [Alembic](https://alembic.sqlalchemy.org), guardadas en `migrations/versions/`. Usan la misma conexión del `.env`.

| Cuándo | Comando |
| --- | --- |
| Después de cada `git pull` que traiga migraciones nuevas | `alembic upgrade head` |
| Cambiaste un modelo en `infrastructure/db/models.py` | `alembic revision --autogenerate -m "qué cambió"`, revisa el archivo generado y súbelo con el cambio |
| Ver en qué versión está tu base | `alembic current` |
| Comprobar que la base coincide con los modelos | `alembic check` |

Una base que ya tenía las tablas de antes de Alembic (por ejemplo, la compartida del equipo) se marca **una sola vez** con `alembic stamp head`. Ese comando no cambia las tablas: solo registra que ya están en la versión inicial.

Con una base compartida, aplica una migración solo cuando su rama ya esté en `main`, para no dejarle al equipo tablas que su código todavía no conoce.

```bash
curl -i http://127.0.0.1:8000/health
```

Con PostgreSQL y el modelo de Requisitos disponibles la respuesta es `200` y `"status":"ok"`, con el estado de cada pieza en `database`, `requirements_model` y `ollama`. Si el modelo no responde (por ejemplo, falta la clave), la API sigue en `200` con `"status":"degraded"`. Sin PostgreSQL la respuesta es `503`.

## API de esta base

| Método | Ruta | Auth |
| --- | --- | --- |
| `GET` | `/health` | No |
| `POST` | `/auth/register` | No |
| `POST` | `/auth/login` | No |
| `GET` | `/auth/me` | Bearer. Datos del usuario autenticado |
| `POST` | `/projects` | Bearer |
| `GET` | `/projects` | Bearer, solo los proyectos del usuario autenticado |
| `GET` | `/projects/{id}` | Bearer. Un proyecto; `404` si no existe o es de otra persona |
| `PATCH` | `/projects/{id}` | Bearer. Cambia `name` y/o `idea_description`. La idea queda fija (`409`) cuando el agente de requisitos ya empezó |
| `DELETE` | `/projects/{id}` | Bearer. Borra el proyecto con sus ejecuciones y requisitos |
| `POST` | `/projects/{id}/requirements` | Bearer. El agente analiza la idea: devuelve preguntas o un borrador de requisitos |
| `GET` | `/projects/{id}/requirements` | Bearer. Estado actual: preguntas pendientes y última versión de los requisitos |
| `POST` | `/runs/{id}/answers` | Bearer. Respuestas a las preguntas, en el mismo orden |
| `POST` | `/requirement-sets/{id}/approve` | Bearer. Aprueba el borrador |
| `PATCH` | `/requirement-sets/{id}` | Bearer. Reemplaza los requisitos del borrador |
| `POST` | `/requirement-sets/{id}/reject` | Bearer. Descarta el borrador y pide uno nuevo con un comentario |
| `POST` | `/projects/{id}/research` | Bearer. El agente investiga y guarda una nueva versión del informe (unos segundos). `409` si los requisitos no están aprobados |
| `GET` | `/projects/{id}/research` | Bearer. Última versión del informe, o `report: null` si todavía no hay |
| `POST` | `/projects/{id}/research/approve` | Bearer. Confirma la última versión del informe (`approved_at`). `409` si todavía no hay informe |
| `POST` | `/projects/{id}/architecture` | Bearer. El agente diseña una nueva versión del plano. `409` si la investigación no está aprobada |
| `GET` | `/projects/{id}/architecture` | Bearer. Última versión del plano, o `document: null` |
| `POST` | `/projects/{id}/architecture/approve` | Bearer. Confirma la última versión del plano. `409` si todavía no hay plano |
| `POST` | `/projects/{id}/development` | Bearer. Empieza a escribir una nueva versión del código y responde `202` enseguida. `409` si la arquitectura no está aprobada o si ya hay una en curso |
| `GET` | `/projects/{id}/development` | Bearer. Última versión: `status` (`running`, `completed`, `failed`), el plan y los archivos escritos hasta ahora |
| `POST` | `/projects/{id}/development/approve` | Bearer. Confirma la última versión terminada. `409` mientras se escribe o si falló |
| `GET` | `/projects/{id}/development/download` | Bearer. La última versión terminada como `.zip`. `409` si todavía no hay una |
| `POST` | `/projects/{id}/qa` | Bearer. El agente revisa la última versión terminada del código y guarda una nueva revisión (`content.model` dice qué modelo la escribió). `409` si los requisitos no están aprobados o no hay código terminado; `503` si ningún modelo respondió |
| `GET` | `/projects/{id}/qa` | Bearer. Última revisión, o `review: null` |

```bash
curl -s -X POST http://127.0.0.1:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"ada@example.com","password":"secret123","full_name":"Ada"}'

curl -s -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"ada@example.com","password":"secret123"}'

curl -s http://127.0.0.1:8000/projects \
  -H "Authorization: Bearer <token>"
```

### Aprobación de cada paso

La persona confirma cada resultado antes de que el siguiente agente lo use, y esa confirmación queda en el servidor (`approved_at`), no en el navegador: se ve igual desde cualquier equipo.

| Paso | Se confirma con | Lo necesita |
| --- | --- | --- |
| Requisitos | `POST /requirement-sets/{id}/approve` | Investigación |
| Investigación | `POST /projects/{id}/research/approve` | Arquitectura |
| Arquitectura | `POST /projects/{id}/architecture/approve` | Desarrollo |
| Desarrollo | `POST /projects/{id}/development/approve` | (informativo; QA no lo exige porque revisa cada corrección) |

Una versión nueva de un paso empieza sin confirmar. Confirmar dos veces no cambia nada.

## Pruebas

```bash
pip install -e ".[dev]"
pytest tests/unit      # sin base de datos ni modelo: usan datos en memoria
pytest                 # todas; las de autenticación necesitan PostgreSQL con `alembic upgrade head`
```

## Contribuir

- `main` está protegida: cada tarea va en su propia rama (`feat/`, `fix/`, `docs/`).
- Todo cambio entra por pull request, revisado por al menos otra persona del equipo.
- Mensajes de commit con el formato `tipo: descripción` (por ejemplo, `feat: agente de requisitos`).
