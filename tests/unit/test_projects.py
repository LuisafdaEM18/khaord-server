"""Project use cases and their HTTP wiring, with in-memory repositories (no database)."""

from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from khaord.api.deps import get_current_user, get_project_service
from khaord.application.exceptions import InvalidProjectData, ProjectLocked, ResourceNotFound
from khaord.application.projects import ProjectService
from khaord.domain.run import Run, RunStatus
from khaord.domain.user import User
from khaord.main import app
from tests.unit.fakes import Projects, Runs, make_project

NOW = datetime.now(timezone.utc)
USER = User(uuid4(), "ada@example.com", "x", "Ada", True, NOW, NOW)


def start_run(runs: Runs, project_id) -> None:
    runs.add(
        Run(
            id=uuid4(),
            project_id=project_id,
            requirement_set_id=None,
            thread_id=None,
            status=RunStatus.WAITING_HUMAN,
            current_step="requirements_questions",
            error_message=None,
            started_at=NOW,
            finished_at=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )


@pytest.fixture
def service() -> tuple[ProjectService, Projects, Runs]:
    projects, runs = Projects(), Runs()
    return ProjectService(projects, runs), projects, runs


def test_get_project_hides_other_users_projects(service) -> None:
    projects_service, projects, _ = service
    project = make_project(projects, USER.id)

    assert projects_service.get_project(USER.id, project.id) == project
    with pytest.raises(ResourceNotFound):
        projects_service.get_project(uuid4(), project.id)
    with pytest.raises(ResourceNotFound):
        projects_service.get_project(USER.id, uuid4())


def test_update_changes_only_the_fields_sent(service) -> None:
    projects_service, projects, _ = service
    project = make_project(projects, USER.id)

    renamed = projects_service.update_project(USER.id, project.id, name="  Pádel Pro  ")

    assert renamed.name == "Pádel Pro"
    assert renamed.idea_description == project.idea_description
    assert renamed.updated_at >= project.updated_at
    with pytest.raises(InvalidProjectData):
        projects_service.update_project(USER.id, project.id, name="   ")


def test_idea_is_fixed_once_the_requirements_agent_started(service) -> None:
    projects_service, projects, runs = service
    project = make_project(projects, USER.id)

    changed = projects_service.update_project(USER.id, project.id, idea_description="Otra idea")
    assert changed.idea_description == "Otra idea"

    start_run(runs, project.id)
    with pytest.raises(ProjectLocked):
        projects_service.update_project(USER.id, project.id, idea_description="Una tercera idea")
    # Sending the same idea back (e.g. a form that posts every field) is not a change.
    same = projects_service.update_project(USER.id, project.id, name="Nuevo", idea_description="Otra idea")
    assert same.name == "Nuevo"


def test_delete_removes_only_own_projects(service) -> None:
    projects_service, projects, _ = service
    project = make_project(projects, USER.id)

    with pytest.raises(ResourceNotFound):
        projects_service.delete_project(uuid4(), project.id)
    projects_service.delete_project(USER.id, project.id)
    assert projects.get_by_id(project.id) is None


@pytest.fixture
def client(service) -> Iterator[tuple[TestClient, Projects, Runs]]:
    projects_service, projects, runs = service
    app.dependency_overrides[get_current_user] = lambda: USER
    app.dependency_overrides[get_project_service] = lambda: projects_service
    # No `with`: the app starts without touching the database.
    yield TestClient(app), projects, runs
    app.dependency_overrides.clear()


def test_project_endpoints(client) -> None:
    http, projects, runs = client
    project = make_project(projects, USER.id)

    assert http.get(f"/projects/{project.id}").json()["name"] == "Torneos"
    assert http.get(f"/projects/{uuid4()}").status_code == 404

    patched = http.patch(f"/projects/{project.id}", json={"name": "Pádel"})
    assert patched.status_code == 200
    assert patched.json()["name"] == "Pádel"
    assert http.patch(f"/projects/{project.id}", json={"name": ""}).status_code == 422

    start_run(runs, project.id)
    assert http.patch(f"/projects/{project.id}", json={"idea_description": "Otra"}).status_code == 409

    assert http.delete(f"/projects/{project.id}").status_code == 204
    assert http.get(f"/projects/{project.id}").status_code == 404
    assert http.delete(f"/projects/{project.id}").status_code == 404


def test_me_returns_the_signed_in_user(client) -> None:
    http, _, _ = client

    body = http.get("/auth/me").json()

    assert body["email"] == USER.email
    assert body["full_name"] == "Ada"
    assert "password_hash" not in body
