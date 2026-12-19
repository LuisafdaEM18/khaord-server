"""API wiring for the architecture endpoints, with the service and the user replaced (no database)."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from khaord.api.deps import get_architecture_service, get_current_user
from khaord.application.architecture import ArchitectureService
from khaord.application.exceptions import ModelUnavailable
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.user import User
from khaord.main import app
from tests.unit.fakes import Documents, Projects, Reports, ScriptedArchitect, Sets, make_project, make_requirement_set
from tests.unit.test_architecture_service import make_report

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
def setup() -> Iterator[tuple[TestClient, Projects, Sets, Reports, ScriptedArchitect]]:
    projects, sets, reports, architect = Projects(), Sets(), Reports(), ScriptedArchitect()
    service = ArchitectureService(projects, sets, reports, Documents(), architect)
    app.dependency_overrides[get_current_user] = lambda: USER
    app.dependency_overrides[get_architecture_service] = lambda: service
    yield TestClient(app), projects, sets, reports, architect
    app.dependency_overrides.clear()


def test_architecture_after_research(setup) -> None:
    client, projects, sets, reports, _ = setup
    project = make_project(projects, USER.id)
    approved = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)

    assert client.get(f"/projects/{project.id}/architecture").json() == {"document": None}
    assert client.post(f"/projects/{project.id}/architecture").status_code == 409

    report = make_report(reports, project, approved)
    created = client.post(f"/projects/{project.id}/architecture")
    assert created.status_code == 201
    document = created.json()["document"]
    assert document["version"] == 1
    assert document["research_report_id"] == str(report.id)
    assert document["content"]["stack"][0]["name"] == "PostgreSQL"
    assert client.get(f"/projects/{project.id}/architecture").json()["document"]["id"] == document["id"]


def test_errors_map_to_http_codes(setup) -> None:
    client, projects, sets, reports, architect = setup
    assert client.get(f"/projects/{uuid4()}/architecture").status_code == 404
    assert client.post(f"/projects/{uuid4()}/architecture").status_code == 404

    def unavailable(*args, **kwargs):
        raise ModelUnavailable("down")

    architect.design = unavailable
    project = make_project(projects, USER.id)
    approved = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_report(reports, project, approved)
    assert client.post(f"/projects/{project.id}/architecture").status_code == 503


def test_needs_an_approved_report_and_approve_confirms_the_plan(setup) -> None:
    client, projects, sets, reports, _ = setup
    project = make_project(projects, USER.id)
    requirements = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    report = make_report(reports, project, requirements, approved=False)

    assert client.post(f"/projects/{project.id}/architecture").status_code == 409
    assert client.post(f"/projects/{project.id}/architecture/approve").status_code == 409

    reports.save(replace(report, approved_at=datetime.now(timezone.utc)))
    assert client.post(f"/projects/{project.id}/architecture").json()["document"]["approved_at"] is None
    approved = client.post(f"/projects/{project.id}/architecture/approve")
    assert approved.status_code == 200 and approved.json()["document"]["approved_at"] is not None
    assert client.post(f"/projects/{uuid4()}/architecture/approve").status_code == 404
