"""QA step: once a build is finished, the agent checks the code against the requirements."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from khaord.application.exceptions import QaNotReady, ResourceNotFound
from khaord.application.ports import (
    CodeBuildRepository,
    ProjectRepository,
    QaReviewRepository,
    RequirementSetRepository,
)
from khaord.domain.code_build import CodeBuild, CodeBuildStatus
from khaord.domain.project import Project
from khaord.domain.qa_review import QaReview
from khaord.domain.requirement_set import RequirementSetStatus


@dataclass(frozen=True, slots=True)
class QaReport:
    """What the agent returns. `content` has summary, verdict, checks and findings."""

    content: dict[str, Any]


class Reviewer(Protocol):
    """The QA agent, seen from the application."""

    def review(
        self,
        idea: str,
        requirements: Sequence[dict[str, Any]],
        files: Sequence[dict[str, str]],
    ) -> QaReport: ...


class QaService:
    def __init__(
        self,
        projects: ProjectRepository,
        requirement_sets: RequirementSetRepository,
        builds: CodeBuildRepository,
        reviews: QaReviewRepository,
        reviewer: Reviewer,
    ) -> None:
        self._projects = projects
        self._sets = requirement_sets
        self._builds = builds
        self._reviews = reviews
        self._reviewer = reviewer

    def get_review(self, user_id: UUID, project_id: UUID) -> QaReview | None:
        project = self._own_project(user_id, project_id)
        reviews = self._reviews.list_by_project(project.id)
        return reviews[0] if reviews else None

    def review(self, user_id: UUID, project_id: UUID) -> QaReview:
        project = self._own_project(user_id, project_id)
        sets = self._sets.list_by_project(project.id)
        current = sets[0] if sets else None
        if current is None or current.status is not RequirementSetStatus.APPROVED:
            raise QaNotReady("Approve the requirements before reviewing the code")
        build = self._finished_build(project.id)
        report = self._reviewer.review(project.idea_description, current.items, build.files)
        previous = self._reviews.list_by_project(project.id)
        return self._reviews.add(
            QaReview(
                id=uuid4(),
                project_id=project.id,
                code_build_id=build.id,
                version=previous[0].version + 1 if previous else 1,
                content=report.content,
                created_at=datetime.now(timezone.utc),
            )
        )

    def _finished_build(self, project_id: UUID) -> CodeBuild:
        for build in self._builds.list_by_project(project_id):
            if build.status is CodeBuildStatus.COMPLETED and build.files:
                return build
        raise QaNotReady("Finish the development before reviewing the code")

    def _own_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = self._projects.get_by_id(project_id)
        if project is None or project.user_id != user_id:
            raise ResourceNotFound("Project not found")
        return project
