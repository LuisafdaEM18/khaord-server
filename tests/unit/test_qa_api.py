"""API wiring for the QA endpoints, with the service and the user replaced (no database)."""

from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from khaord.api.deps import get_current_user, get_qa_service
from khaord.application.exceptions import ModelUnavailable
from khaord.application.qa import QaService
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.user import User
from khaord.main import app
from tests.unit.fakes import (
    Builds,
    Projects,
    Reviews,
    ScriptedReviewer,
    Sets,
    make_build,
    make_project,
    make_requirement_set,
)

USER = User(
    id=uuid4(),
    email="ada@example.com",
    password_hash="x",
    full_name="Ada",
    is_active=True,
    created_at=datetime.now(timezone.utc),
    updated_at=datetime.now(timezone.utc),
)


class FailingReviewer:
    def review(self, idea, requirements, files):
        raise ModelUnavailable("No QA model answered")


@pytest.fixture
def setup() -> Iterator[tuple[TestClient, Projects, Sets, Builds, dict]]:
    projects, sets, builds, reviews = Projects(), Sets(), Builds(), Reviews()
    reviewer = {"agent": ScriptedReviewer()}
    app.dependency_overrides[get_current_user] = lambda: USER
    app.dependency_overrides[get_qa_service] = lambda: QaService(projects, sets, builds, reviews, reviewer["agent"])
    yield TestClient(app), projects, sets, builds, reviewer
    app.dependency_overrides.clear()


def test_a_review_is_saved_and_read_back(setup) -> None:
    client, projects, sets, builds, _ = setup
    project = make_project(projects, USER.id)

    assert client.get(f"/projects/{project.id}/qa").json() == {"review": None}
    assert client.post(f"/projects/{project.id}/qa").status_code == 409  # no requirements yet

    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    assert client.post(f"/projects/{project.id}/qa").status_code == 409  # no finished code yet

    build = make_build(builds, project)
    created = client.post(f"/projects/{project.id}/qa")
    assert created.status_code == 201
    review = created.json()["review"]
    assert review["version"] == 1
    assert review["code_build_id"] == str(build.id)
    assert review["content"]["verdict"] == "aprobar"
    assert review["content"]["model"] == "gemini/test"

    assert client.get(f"/projects/{project.id}/qa").json()["review"]["id"] == review["id"]


def test_no_model_answering_is_a_503(setup) -> None:
    client, projects, sets, builds, reviewer = setup
    project = make_project(projects, USER.id)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_build(builds, project)
    reviewer["agent"] = FailingReviewer()

    response = client.post(f"/projects/{project.id}/qa")

    assert response.status_code == 503
    assert client.get(f"/projects/{project.id}/qa").json() == {"review": None}


def test_another_persons_project_is_a_404(setup) -> None:
    client, projects, _sets, _builds, _ = setup
    project = make_project(projects, uuid4())

    assert client.get(f"/projects/{project.id}/qa").status_code == 404
    assert client.post(f"/projects/{project.id}/qa").status_code == 404
