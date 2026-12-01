# khaord-server

**KHAORD — Chaos into Creation.** Servidor de la plataforma que convierte ideas en lenguaje natural en aplicaciones web mediante agentes de IA que colaboran entre sí.

Este repositorio contiene la API, la orquestación de agentes y la persistencia. El cliente web vive en [Khaord](https://github.com/LuisafdaEM18/Khaord).

## Alcance del MVP

1. El usuario se registra e inicia sesión.
2. Crea un proyecto y describe la aplicación que quiere construir.
3. El **agente de requisitos** analiza la idea y, si falta información, hace preguntas.
4. El usuario revisa los requisitos y los **aprueba, edita o rechaza**.
5. Todo queda guardado para poder pausar y retomar el proceso.

Los agentes de investigación, arquitectura, desarrollo y QA se agregan después del MVP.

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
├── domain/              # entidades y reglas, Python puro
├── application/         # casos de uso e interfaces (puertos)
├── infrastructure/
│   ├── agents/          # LangGraph + Ollama: grafo, nodos, prompts
│   └── db/              # PostgreSQL: modelos y repositorios
└── api/                 # routers de FastAPI y esquemas
tests/
├── unit/
└── integration/
```

| Capa | Responsabilidad | No debe importar |
| --- | --- | --- |
| `domain` | Qué es un usuario, un proyecto, una ejecución, un requisito | FastAPI, SQLAlchemy, LangGraph |
| `application` | Qué puede hacer el usuario (casos de uso) | FastAPI, SQLAlchemy, LangGraph |
| `infrastructure` | Con qué tecnología se hace | `api` |
| `api` | Cómo llega la petición HTTP | `infrastructure` directamente |

## Requisitos previos

- Python 3.11 o superior
- PostgreSQL (o Docker para levantarlo)
- [Ollama](https://ollama.com) con al menos un modelo descargado

## Puesta en marcha

> En construcción: los comandos se completarán cuando se configure el proyecto.

```bash
# 1. Copiar las variables de entorno
cp .env.example .env

# 2. Instalar dependencias
# 3. Levantar PostgreSQL
# 4. Ejecutar el servidor
```

## Contribuir

- `main` está protegida: cada tarea va en su propia rama (`feat/`, `fix/`, `docs/`).
- Todo cambio entra por pull request, revisado por al menos otra persona del equipo.
- Mensajes de commit con el formato `tipo: descripción` (por ejemplo, `feat: agente de requisitos`).
