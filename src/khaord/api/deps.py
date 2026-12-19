from collections.abc import Callable, Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from khaord.application.auth import AuthService
from khaord.application.exceptions import InvalidToken
from khaord.application.ports import LanguageModel
from khaord.application.projects import ProjectService
from khaord.application.requirements import RequirementsService
from khaord.application.research import ResearchService
from khaord.application.architecture import ArchitectureService
from khaord.application.development import DevelopmentService
from khaord.application.qa import QaService
from khaord.domain.user import User
from khaord.infrastructure.db.repositories import (
    SqlAlchemyArchitectureRepository,
    SqlAlchemyClarificationRepository,
    SqlAlchemyCodeBuildRepository,
    SqlAlchemyProjectRepository,
    SqlAlchemyQaReviewRepository,
    SqlAlchemyRequirementSetRepository,
    SqlAlchemyResearchReportRepository,
    SqlAlchemyRunRepository,
    SqlAlchemyUserRepository,
)
from khaord.infrastructure.db.session import SessionLocal
from khaord.infrastructure.llm.models import (
    architecture_language_model,
    development_language_models,
    qa_language_models,
    requirements_language_model,
    research_language_model,
)
from khaord.infrastructure.ollama.agents.architecture import ArchitectureAgent
from khaord.infrastructure.ollama.agents.development import DevelopmentAgent
from khaord.infrastructure.ollama.agents.qa import FALLBACK_FILE_CHARS, FALLBACK_TOTAL_CHARS, QaAgent, Reader
from khaord.infrastructure.ollama.agents.requirements import RequirementsAgent
from khaord.infrastructure.ollama.agents.research import ResearchAgent
from khaord.infrastructure.ollama.client import language_model
from khaord.infrastructure.search.tavily import web_searcher
from khaord.infrastructure.security import JwtTokenProvider, PasslibPasswordHasher

_bearer = HTTPBearer(auto_error=False)


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session)]


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(
        users=SqlAlchemyUserRepository(session),
        passwords=PasslibPasswordHasher(),
        tokens=JwtTokenProvider(),
    )


def get_project_service(session: SessionDep) -> ProjectService:
    return ProjectService(
        projects=SqlAlchemyProjectRepository(session),
        runs=SqlAlchemyRunRepository(session),
    )


def get_requirements_service(session: SessionDep) -> RequirementsService:
    return RequirementsService(
        projects=SqlAlchemyProjectRepository(session),
        runs=SqlAlchemyRunRepository(session),
        requirement_sets=SqlAlchemyRequirementSetRepository(session),
        clarifications=SqlAlchemyClarificationRepository(session),
        analyst=RequirementsAgent(requirements_language_model),
    )


def get_research_service(session: SessionDep) -> ResearchService:
    return ResearchService(
        projects=SqlAlchemyProjectRepository(session),
        requirement_sets=SqlAlchemyRequirementSetRepository(session),
        reports=SqlAlchemyResearchReportRepository(session),
        researcher=ResearchAgent(research_language_model, web_searcher),
    )


def get_architecture_service(session: SessionDep) -> ArchitectureService:
    return ArchitectureService(
        projects=SqlAlchemyProjectRepository(session),
        requirement_sets=SqlAlchemyRequirementSetRepository(session),
        reports=SqlAlchemyResearchReportRepository(session),
        documents=SqlAlchemyArchitectureRepository(session),
        architect=ArchitectureAgent(architecture_language_model),
    )


def _development_service(session: Session) -> DevelopmentService:
    return DevelopmentService(
        projects=SqlAlchemyProjectRepository(session),
        requirement_sets=SqlAlchemyRequirementSetRepository(session),
        documents=SqlAlchemyArchitectureRepository(session),
        builds=SqlAlchemyCodeBuildRepository(session),
        developer=DevelopmentAgent(development_language_models),
        # Commit each saved step, so other requests see the build and its progress right away.
        checkpoint=session.commit,
    )


def _qa_readers() -> list[Reader]:
    readers = []
    for name, model in qa_language_models:
        if name.startswith("groq/"):
            readers.append(Reader(name, model, FALLBACK_FILE_CHARS, FALLBACK_TOTAL_CHARS))
        else:
            readers.append(Reader(name, model))
    return readers


def get_qa_service(session: SessionDep) -> QaService:
    return QaService(
        projects=SqlAlchemyProjectRepository(session),
        requirement_sets=SqlAlchemyRequirementSetRepository(session),
        builds=SqlAlchemyCodeBuildRepository(session),
        reviews=SqlAlchemyQaReviewRepository(session),
        reviewer=QaAgent(_qa_readers()),
    )


def get_development_service(session: SessionDep) -> DevelopmentService:
    return _development_service(session)


def run_build(build_id: UUID) -> None:
    """Write a build after the response is sent, with its own session (the request's is closed)."""
    with SessionLocal() as session:
        _development_service(session).run(build_id)
        session.commit()


def get_build_runner() -> Callable[[UUID], None]:
    return run_build


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]
RequirementsServiceDep = Annotated[RequirementsService, Depends(get_requirements_service)]
ResearchServiceDep = Annotated[ResearchService, Depends(get_research_service)]
ArchitectureServiceDep = Annotated[ArchitectureService, Depends(get_architecture_service)]
DevelopmentServiceDep = Annotated[DevelopmentService, Depends(get_development_service)]
QaServiceDep = Annotated[QaService, Depends(get_qa_service)]
BuildRunnerDep = Annotated[Callable[[UUID], None], Depends(get_build_runner)]


def get_language_model() -> LanguageModel:
    return language_model


LanguageModelDep = Annotated[LanguageModel, Depends(get_language_model)]


def get_current_user(
    auth: AuthServiceDep,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return auth.authenticate(credentials.credentials)
    except InvalidToken as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


CurrentUser = Annotated[User, Depends(get_current_user)]
