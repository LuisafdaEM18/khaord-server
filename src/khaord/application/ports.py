from collections.abc import Mapping, Sequence
from typing import Any, Protocol
from uuid import UUID

from khaord.application.model import ModelMessage, WebPage
from khaord.domain.clarification import Clarification
from khaord.domain.project import Project
from khaord.domain.requirement_set import RequirementSet
from khaord.domain.architecture import ArchitectureDocument
from khaord.domain.code_build import CodeBuild
from khaord.domain.qa_review import QaReview
from khaord.domain.research_report import ResearchReport
from khaord.domain.run import Run
from khaord.domain.user import User


class UserRepository(Protocol):
    def add(self, user: User) -> User: ...

    def get_by_email(self, email: str) -> User | None: ...

    def get_by_id(self, user_id: UUID) -> User | None: ...


class ProjectRepository(Protocol):
    def add(self, project: Project) -> Project: ...

    def list_by_user(self, user_id: UUID) -> list[Project]: ...

    def get_by_id(self, project_id: UUID) -> Project | None: ...

    def save(self, project: Project) -> Project: ...

    def delete(self, project_id: UUID) -> None: ...


class RequirementSetRepository(Protocol):
    def add(self, requirement_set: RequirementSet) -> RequirementSet: ...

    def get_by_id(self, requirement_set_id: UUID) -> RequirementSet | None: ...

    def list_by_project(self, project_id: UUID) -> list[RequirementSet]: ...

    def save(self, requirement_set: RequirementSet) -> RequirementSet: ...


class RunRepository(Protocol):
    def add(self, run: Run) -> Run: ...

    def get_by_id(self, run_id: UUID) -> Run | None: ...

    def list_by_project(self, project_id: UUID) -> list[Run]: ...

    def get_by_requirement_set(self, requirement_set_id: UUID) -> Run | None: ...

    def save(self, run: Run) -> Run: ...


class ClarificationRepository(Protocol):
    def add(self, clarification: Clarification) -> Clarification: ...

    def save(self, clarification: Clarification) -> Clarification: ...

    def list_by_run(self, run_id: UUID) -> list[Clarification]: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, plain_password: str, password_hash: str) -> bool: ...


class TokenProvider(Protocol):
    def issue(self, user_id: UUID) -> str: ...

    def read_user_id(self, token: str) -> UUID: ...


class LanguageModel(Protocol):
    """Chat completion used by every agent, local (Ollama) or in the cloud.

    With `json_schema`, the model must answer with JSON that matches it.
    """

    def complete(
        self,
        messages: Sequence[ModelMessage],
        json_schema: Mapping[str, Any] | None = None,
    ) -> str: ...

    def available(self) -> bool: ...


class WebSearcher(Protocol):
    """A web search service (Tavily). Agents use it to read about the world before answering."""

    def search(self, query: str, max_results: int) -> list[WebPage]: ...


class ResearchReportRepository(Protocol):
    def add(self, report: ResearchReport) -> ResearchReport: ...

    def save(self, report: ResearchReport) -> ResearchReport: ...

    def list_by_project(self, project_id: UUID) -> list[ResearchReport]:
        """Newest version first."""
        ...


class ArchitectureRepository(Protocol):
    def add(self, document: ArchitectureDocument) -> ArchitectureDocument: ...

    def save(self, document: ArchitectureDocument) -> ArchitectureDocument: ...

    def list_by_project(self, project_id: UUID) -> list[ArchitectureDocument]:
        """Newest version first."""
        ...


class QaReviewRepository(Protocol):
    def add(self, review: QaReview) -> QaReview: ...

    def list_by_project(self, project_id: UUID) -> list[QaReview]:
        """Newest version first."""
        ...


class CodeBuildRepository(Protocol):
    def add(self, build: CodeBuild) -> CodeBuild: ...

    def get_by_id(self, build_id: UUID) -> CodeBuild | None: ...

    def list_by_project(self, project_id: UUID) -> list[CodeBuild]:
        """Newest version first."""
        ...

    def save(self, build: CodeBuild) -> CodeBuild: ...
