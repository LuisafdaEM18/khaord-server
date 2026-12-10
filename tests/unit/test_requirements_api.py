"""API wiring for the requirements endpoints, with the service and the user replaced (no database)."""

from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from khaord.api.deps import get_current_user, get_requirements_service
from khaord.application.exceptions import ModelUnavailable
from khaord.application.requirements import RequirementsService
from khaord.domain.user import User
from khaord.main import app
from tests.unit.fakes import DRAFT, QUESTIONS, Clarifications, Projects, Runs, ScriptedAnalyst, Sets, make_project

USER = User(
    id=uuid4(),
    email="ada@example.com",
    password_hash="x",
    full_name="Ada",
    is_active=True,
    created_at=datetime.now(timezone.utc),
    updated_at=datetime.now(timezone.utc),
)


@pytest.fixture
def setup() -> Iterator[tuple[TestClient, Projects, ScriptedAnalyst]]:
    projects = Projects()
    analyst = ScriptedAnalyst(QUESTIONS, DRAFT)
    service = RequirementsService(projects, Runs(), Sets(), Clarifications(), analyst)
    app.dependency_overrides[get_current_user] = lambda: USER
    app.dependency_overrides[get_requirements_service] = lambda: service
    # No `with`: the startup that creates database tables does not run.
    yield TestClient(app), projects, analyst
    app.dependency_overrides.clear()


def test_full_flow_questions_answers_and_approval(setup) -> None:
    client, projects, _ = setup
    project = make_project(projects, USER.id)

    started = client.post(f"/projects/{project.id}/requirements")
    assert started.status_code == 201
    assert started.json()["questions"] == QUESTIONS.questions

    answered = client.post(f"/runs/{started.json()['run']['id']}/answers", json={"answers": ["Jugadores", "No"]})
    assert answered.status_code == 200
    draft = answered.json()["requirement_set"]
    assert draft["items"][0]["code"] == "RF-01"

    approved = client.post(f"/requirement-sets/{draft['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["run"]["status"] == "completed"
    assert client.get(f"/projects/{project.id}/requirements").json()["requirement_set"]["status"] == "approved"


def test_errors_map_to_http_codes(setup) -> None:
    client, projects, analyst = setup
    project = make_project(projects, USER.id)

    assert client.post(f"/projects/{uuid4()}/requirements").status_code == 404
    client.post(f"/projects/{project.id}/requirements")
    assert client.post(f"/projects/{project.id}/requirements").status_code == 409

    def unavailable(*args, **kwargs):
        raise ModelUnavailable("down")

    analyst.analyze = unavailable
    other = make_project(projects, USER.id)
    assert client.post(f"/projects/{other.id}/requirements").status_code == 503
