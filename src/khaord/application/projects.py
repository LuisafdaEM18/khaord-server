from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID, uuid4

from khaord.application.exceptions import InvalidProjectData, ProjectLocked, ResourceNotFound
from khaord.application.ports import ProjectRepository, RunRepository
from khaord.domain.project import Project, ProjectStatus


class ProjectService:
    def __init__(self, projects: ProjectRepository, runs: RunRepository) -> None:
        self._projects = projects
        self._runs = runs

    def create_project(self, user_id: UUID, name: str, idea_description: str) -> Project:
        clean_name = name.strip()
        clean_idea = idea_description.strip()
        if not clean_name or not clean_idea:
            raise InvalidProjectData("Name and idea description are required")

        now = datetime.now(timezone.utc)
        project = Project(
            id=uuid4(),
            user_id=user_id,
            name=clean_name,
            idea_description=clean_idea,
            status=ProjectStatus.DRAFT,
            settings={},
            created_at=now,
            updated_at=now,
        )
        return self._projects.add(project)

    def list_projects(self, user_id: UUID) -> list[Project]:
        return self._projects.list_by_user(user_id)

    def get_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = self._projects.get_by_id(project_id)
        # Someone else's project answers like a missing one, so ids can't be probed.
        if project is None or project.user_id != user_id:
            raise ResourceNotFound("Project not found")
        return project

    def update_project(
        self,
        user_id: UUID,
        project_id: UUID,
        *,
        name: str | None = None,
        idea_description: str | None = None,
    ) -> Project:
        project = self.get_project(user_id, project_id)
        changes: dict[str, str] = {}

        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise InvalidProjectData("Name cannot be empty")
            changes["name"] = clean_name

        if idea_description is not None:
            clean_idea = idea_description.strip()
            if not clean_idea:
                raise InvalidProjectData("Idea description cannot be empty")
            # The agents' questions and requirements come from the idea, so it is fixed once they start.
            if clean_idea != project.idea_description and self._runs.list_by_project(project.id):
                raise ProjectLocked("The idea can't change once the requirements agent has started")
            changes["idea_description"] = clean_idea

        if not changes:
            return project
        return self._projects.save(replace(project, **changes, updated_at=datetime.now(timezone.utc)))

    def delete_project(self, user_id: UUID, project_id: UUID) -> None:
        project = self.get_project(user_id, project_id)
        self._projects.delete(project.id)
