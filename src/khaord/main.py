from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from khaord.api.architecture import router as architecture_router
from khaord.api.development import router as development_router
from khaord.api.qa import router as qa_router
from khaord.api.auth import router as auth_router
from khaord.api.projects import router as projects_router
from khaord.api.requirements import router as requirements_router
from khaord.api.research import router as research_router
from khaord.config import settings
from khaord.infrastructure.db.session import engine
from khaord.infrastructure.llm.models import requirements_language_model
from khaord.infrastructure.ollama.client import language_model


# The schema is managed by Alembic (`alembic upgrade head`), not created at startup.
app = FastAPI(title=settings.app_name)
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(requirements_router)
app.include_router(research_router)
app.include_router(architecture_router)
app.include_router(development_router)
app.include_router(qa_router)


def check_database() -> str:
    """Return "ok" when PostgreSQL accepts a connection, otherwise "unavailable"."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except SQLAlchemyError:
        return "unavailable"


def check_ollama() -> str:
    """Return "ok" when the Ollama daemon answers, otherwise "unavailable"."""
    return "ok" if language_model.available() else "unavailable"


def check_requirements_model() -> str:
    """Return "ok" when the requirements agent's model provider answers, otherwise "unavailable"."""
    return "ok" if requirements_language_model.available() else "unavailable"


@app.get("/health")
def health() -> JSONResponse:
    database = check_database()
    ollama = check_ollama()
    requirements_model = check_requirements_model()
    status = "ok" if database == "ok" and requirements_model == "ok" else "degraded"
    status_code = 200 if database == "ok" else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": status,
            "database": database,
            "ollama": ollama,
            "requirements_model": requirements_model,
        },
    )
