"""Architecture step: once a research report exists, the agent designs the screens, data and API
the next agent will program.

Each run saves a new version; the newest one is the project's architecture. The person confirms it
in the client before treating it as approved.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from khaord.application.exceptions import ArchitectureNotReady, ResourceNotFound
from khaord.application.ports import (
    ArchitectureRepository,
    ProjectRepository,
    RequirementSetRepository,
    ResearchReportRepository,
)
from khaord.domain.architecture import ArchitectureDocument
from khaord.domain.project import Project
from khaord.domain.requirement_set import RequirementSetStatus


@dataclass(frozen=True, slots=True)
class ArchitecturePlan:
    """What the agent returns. `content` has summary, stack, screens, entities, endpoints, decisions."""

    content: dict[str, Any]


class Architect(Protocol):
    """The architecture agent, seen from the application."""

    def design(self, idea: str, requirements: Sequence[dict[str, Any]], research: dict[str, Any], note: str = "") -> ArchitecturePlan: ...


class ArchitectureService:
    def __init__(
        self,
        projects: ProjectRepository,
        requirement_sets: RequirementSetRepository,
        reports: ResearchReportRepository,
        documents: ArchitectureRepository,
        architect: Architect,
    ) -> None:
        self._projects = projects
        self._sets = requirement_sets
        self._reports = reports
        self._documents = documents
        self._architect = architect

    def get_document(self, user_id: UUID, project_id: UUID) -> ArchitectureDocument | None:
        project = self._own_project(user_id, project_id)
        documents = self._documents.list_by_project(project.id)
        return documents[0] if documents else None

    def approve(self, user_id: UUID, project_id: UUID) -> ArchitectureDocument:
        """Confirm the latest architecture, so code can be written from it. Repeating is harmless."""
        project = self._own_project(user_id, project_id)
        documents = self._documents.list_by_project(project.id)
        if not documents:
            raise ArchitectureNotReady("Design the architecture before approving it")
        if documents[0].approved_at is not None:
            return documents[0]
        return self._documents.save(replace(documents[0], approved_at=datetime.now(timezone.utc)))

    def design(self, user_id: UUID, project_id: UUID, note: str = "") -> ArchitectureDocument:
        project = self._own_project(user_id, project_id)
        sets = self._sets.list_by_project(project.id)
        current = sets[0] if sets else None
        if current is None or current.status is not RequirementSetStatus.APPROVED:
            raise ArchitectureNotReady("Approve the requirements before designing the architecture")
        reports = self._reports.list_by_project(project.id)
        if not reports:
            raise ArchitectureNotReady("Research the project before designing the architecture")
        report = reports[0]
        if report.approved_at is None:
            raise ArchitectureNotReady("Approve the research before designing the architecture")

        plan = self._architect.design(project.idea_description, current.items, report.content, note.strip())
        previous = self._documents.list_by_project(project.id)
        return self._documents.add(
            ArchitectureDocument(
                id=uuid4(),
                project_id=project.id,
                research_report_id=report.id,
                version=previous[0].version + 1 if previous else 1,
                content=plan.content,
                created_at=datetime.now(timezone.utc),
            )
        )

    def _own_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = self._projects.get_by_id(project_id)
        if project is None or project.user_id != user_id:
            raise ResourceNotFound("Project not found")
        return project
