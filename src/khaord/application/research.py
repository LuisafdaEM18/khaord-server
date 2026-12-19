"""Research step: once the requirements are approved, the agent searches the web for similar
products, suitable technologies and risks, and saves a report the next agents build on.

Each run saves a new version; the newest one is the project's report."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from khaord.application.exceptions import ResearchNotReady, ResourceNotFound
from khaord.application.model import WebSource
from khaord.application.ports import ProjectRepository, RequirementSetRepository, ResearchReportRepository
from khaord.domain.project import Project
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.research_report import ResearchReport


@dataclass(frozen=True, slots=True)
class ResearchFindings:
    """What the agent returns. `content` has: summary, similar_products, technologies, risks."""

    content: dict[str, Any]
    sources: list[WebSource]
    searched_web: bool


class Researcher(Protocol):
    """The research agent, seen from the application."""

    def research(self, idea: str, requirements: Sequence[dict[str, Any]], note: str = "") -> ResearchFindings: ...


class ResearchService:
    def __init__(
        self,
        projects: ProjectRepository,
        requirement_sets: RequirementSetRepository,
        reports: ResearchReportRepository,
        researcher: Researcher,
    ) -> None:
        self._projects = projects
        self._sets = requirement_sets
        self._reports = reports
        self._researcher = researcher

    def get_report(self, user_id: UUID, project_id: UUID) -> ResearchReport | None:
        project = self._own_project(user_id, project_id)
        reports = self._reports.list_by_project(project.id)
        return reports[0] if reports else None

    def approve(self, user_id: UUID, project_id: UUID) -> ResearchReport:
        """Confirm the latest report, so the architecture can be designed from it. Repeating is harmless."""
        project = self._own_project(user_id, project_id)
        reports = self._reports.list_by_project(project.id)
        if not reports:
            raise ResearchNotReady("Research the project before approving the report")
        if reports[0].approved_at is not None:
            return reports[0]
        return self._reports.save(replace(reports[0], approved_at=datetime.now(timezone.utc)))

    def research(self, user_id: UUID, project_id: UUID, note: str = "") -> ResearchReport:
        project = self._own_project(user_id, project_id)
        sets = self._sets.list_by_project(project.id)
        current = sets[0] if sets else None
        if current is None or current.status is not RequirementSetStatus.APPROVED:
            raise ResearchNotReady("Approve the requirements before researching")

        findings = self._researcher.research(project.idea_description, current.items, note.strip())
        previous = self._reports.list_by_project(project.id)
        return self._reports.add(
            ResearchReport(
                id=uuid4(),
                project_id=project.id,
                requirement_set_id=current.id,
                version=previous[0].version + 1 if previous else 1,
                content=findings.content,
                sources=[{"title": s.title, "url": s.url} for s in findings.sources],
                searched_web=findings.searched_web,
                created_at=datetime.now(timezone.utc),
            )
        )

    def _own_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = self._projects.get_by_id(project_id)
        if project is None or project.user_id != user_id:
            raise ResourceNotFound("Project not found")
        return project
