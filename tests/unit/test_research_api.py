"""API wiring for the research endpoints, with the service and the user replaced (no database)."""

from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from khaord.api.deps import get_current_user, get_research_service
from khaord.application.exceptions import ModelUnavailable
from khaord.application.research import ResearchService
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.user import User
from khaord.main import app
from tests.unit.fakes import Projects, Reports, ScriptedResearcher, Sets, make_project, make_requirement_set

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
def setup() -> Iterator[tuple[TestClient, Projects, Sets, ScriptedResearcher]]:
    projects, sets, researcher = Projects(), Sets(), ScriptedResearcher()
    service = ResearchService(projects, sets, Reports(), researcher)
    app.dependency_overrides[get_current_user] = lambda: USER
    app.dependency_overrides[get_research_service] = lambda: service
    yield TestClient(app), projects, sets, researcher
    app.dependency_overrides.clear()


def test_research_after_approval(setup) -> None:
    client, projects, sets, _ = setup
    project = make_project(projects, USER.id)

    assert client.get(f"/projects/{project.id}/research").json() == {"report": None}
    assert client.post(f"/projects/{project.id}/research").status_code == 409

    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    created = client.post(f"/projects/{project.id}/research")
    assert created.status_code == 201
    report = created.json()["report"]
    assert report["version"] == 1
    assert report["searched_web"] is True
    assert report["sources"] == [{"title": "HayCancha", "url": "https://www.haycancha.app/"}]
    assert report["content"]["similar_products"][0]["name"] == "HayCancha"
    assert client.get(f"/projects/{project.id}/research").json()["report"]["id"] == report["id"]


def test_errors_map_to_http_codes(setup) -> None:
    client, projects, sets, researcher = setup
    assert client.get(f"/projects/{uuid4()}/research").status_code == 404
    assert client.post(f"/projects/{uuid4()}/research").status_code == 404

    def unavailable(*args, **kwargs):
        raise ModelUnavailable("down")

    researcher.research = unavailable
    project = make_project(projects, USER.id)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    assert client.post(f"/projects/{project.id}/research").status_code == 503


def test_approve_confirms_the_latest_report(setup) -> None:
    client, projects, sets, _ = setup
    project = make_project(projects, USER.id)
    assert client.post(f"/projects/{project.id}/research/approve").status_code == 409

    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    assert client.post(f"/projects/{project.id}/research").json()["report"]["approved_at"] is None
    approved = client.post(f"/projects/{project.id}/research/approve")
    assert approved.status_code == 200
    assert approved.json()["report"]["approved_at"] is not None
    assert client.get(f"/projects/{project.id}/research").json()["report"]["approved_at"] is not None
    assert client.post(f"/projects/{uuid4()}/research/approve").status_code == 404
