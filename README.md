# khaord-server

**KHAORD — Chaos into Creation.** Servidor de la plataforma que convierte ideas en lenguaje natural en aplicaciones web mediante agentes de IA que colaboran entre sí.

Este repositorio contiene la API, la orquestación de agentes y la persistencia. El cliente web vive en [Khaord](https://github.com/LuisafdaEM18/Khaord).

## Alcance del MVP

1. El usuario se registra e inicia sesión.
2. Crea un proyecto y describe la aplicación que quiere construir.
3. El **agente de requisitos** analiza la idea y, si falta información, hace preguntas.
4. El usuario revisa los requisitos y los **aprueba, edita o rechaza**.
5. Todo queda guardado para poder pausar y retomar el proceso.

Los agentes de investigación, arquitectura, desarrollo y QA se agregan después del MVP. Todos viven en `infrastructure/ollama/agents` y hablan con el mismo cliente de Ollama.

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
├── main.py                 # app, arranque de tablas y GET /health
├── domain/                 # entidades y reglas, Python puro
├── application/            # casos de uso (auth, projects) y puertos
├── infrastructure/
│   ├── security.py         # bcrypt y JWT
│   ├── db/                 # PostgreSQL: modelos y repositorios
│   └── ollama/
│       ├── client.py       # cliente compartido por todos los agentes
│       └── agents/         # un módulo por agente; heredan de Agent
└── api/                    # routers y composición (deps.py)
```

Cada agente nuevo es una clase en `infrastructure/ollama/agents` con `name` y un método que llama a `complete`. Al definirse queda en el registro `AGENTS`. El puerto `LanguageModel` es lo único que deben usar; la URL y el modelo salen de `OLLAMA_BASE_URL` y `OLLAMA_MODEL`.

| Capa | Responsabilidad | No debe importar |
| --- | --- | --- |
| `domain` | Qué es un usuario, un proyecto, una ejecución, un requisito | FastAPI, SQLAlchemy, LangGraph |
| `application` | Qué puede hacer el usuario (casos de uso) | FastAPI, SQLAlchemy, LangGraph |
| `infrastructure` | Con qué tecnología se hace | `api` |
| `api` | Cómo llega la petición HTTP | Los routers no importan `infrastructure`. `deps.py` y `main.py` componen los adaptadores |

## Requisitos previos

- Python 3.11 o superior
- Docker, para levantar PostgreSQL

Ollama hace falta para ejecutar agentes. La API de usuarios y proyectos arranca igual si el daemon no está levantado.

## Puesta en marcha

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
docker compose up -d
uvicorn khaord.main:app --reload --host 0.0.0.0 --port 8000
```

Al arrancar, `init_db()` crea las tablas del MVP si todavía no existen.

```bash
curl -i http://127.0.0.1:8000/health
```

Con PostgreSQL y Ollama en marcha la respuesta es `200` y `{"status":"ok","database":"ok","ollama":"ok"}`. Si Ollama no responde, la API sigue en `200` con `"status":"degraded"` y `"ollama":"unavailable"`. Sin PostgreSQL la respuesta es `503`.

## API de esta base

| Método | Ruta | Auth |
| --- | --- | --- |
| `GET` | `/health` | No |
| `POST` | `/auth/register` | No |
| `POST` | `/auth/login` | No |
| `POST` | `/projects` | Bearer |
| `GET` | `/projects` | Bearer, solo los proyectos del usuario autenticado |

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

## Contribuir

- `main` está protegida: cada tarea va en su propia rama (`feat/`, `fix/`, `docs/`).
- Todo cambio entra por pull request, revisado por al menos otra persona del equipo.
- Mensajes de commit con el formato `tipo: descripción` (por ejemplo, `feat: agente de requisitos`).
