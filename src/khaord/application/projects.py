from datetime import datetime, timezone
from uuid import UUID, uuid4

from khaord.application.exceptions import InvalidProjectData
from khaord.application.ports import ProjectRepository
from khaord.domain.project import Project, ProjectStatus


class ProjectService:
    def __init__(self, projects: ProjectRepository) -> None:
        self._projects = projects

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
