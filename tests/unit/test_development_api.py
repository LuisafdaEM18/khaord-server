"""API wiring for the development endpoints, with the service and the user replaced (no database)."""

import io
import zipfile
from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from khaord.api.deps import get_build_runner, get_current_user, get_development_service
from khaord.application.development import DevelopmentService
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.user import User
from khaord.main import app
from tests.unit.fakes import Builds, Documents, Projects, ScriptedDeveloper, Sets, make_document, make_project, make_requirement_set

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
def setup() -> Iterator[tuple[TestClient, Projects, Sets, Documents, DevelopmentService]]:
    projects, sets, documents = Projects(), Sets(), Documents()
    service = DevelopmentService(projects, sets, documents, Builds(), ScriptedDeveloper())
    app.dependency_overrides[get_current_user] = lambda: USER
    app.dependency_overrides[get_development_service] = lambda: service
    # TestClient runs background tasks right after the response, so the build finishes in the test.
    app.dependency_overrides[get_build_runner] = lambda: service.run
    yield TestClient(app), projects, sets, documents, service
    app.dependency_overrides.clear()


def test_start_runs_in_the_background_and_the_zip_has_every_file(setup) -> None:
    client, projects, sets, documents, _ = setup
    project = make_project(projects, USER.id)

    assert client.get(f"/projects/{project.id}/development").json() == {"build": None}
    assert client.post(f"/projects/{project.id}/development").status_code == 409
    assert client.get(f"/projects/{project.id}/development/download").status_code == 409

    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_document(documents, project)
    started = client.post(f"/projects/{project.id}/development", json={"note": "Usa SQLite"})
    assert started.status_code == 202
    assert started.json()["build"]["status"] == "running"

    build = client.get(f"/projects/{project.id}/development").json()["build"]
    assert build["status"] == "completed"
    assert [f["path"] for f in build["files"]] == ["backend/db.js", "backend/server.js", "README.md"]

    download = client.get(f"/projects/{project.id}/development/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    assert 'filename="khaord-v1.zip"' in download.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(download.content)).namelist()
    assert names == ["backend/db.js", "backend/server.js", "README.md"]


def test_a_revision_keeps_the_note_and_the_flag(setup) -> None:
    client, projects, sets, documents, _service = setup
    project = make_project(projects, USER.id)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_document(documents, project)

    started = client.post(
        f"/projects/{project.id}/development",
        json={"note": "RF-01 no cumple: valida la fecha", "revise": True},
    )
    assert started.status_code == 202

    build = client.get(f"/projects/{project.id}/development").json()["build"]
    assert build["status"] == "completed"
    assert build["plan"]["revise"] is True
    assert build["plan"]["note"] == "RF-01 no cumple: valida la fecha"


def test_someone_elses_project_is_not_found(setup) -> None:
    client, *_ = setup
    for request in (client.get, client.post):
        assert request(f"/projects/{uuid4()}/development").status_code == 404
    assert client.get(f"/projects/{uuid4()}/development/download").status_code == 404


def test_approve_needs_a_finished_build(setup) -> None:
    client, projects, sets, documents, _ = setup
    project = make_project(projects, USER.id)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_document(documents, project, approved=False)

    assert client.post(f"/projects/{project.id}/development").status_code == 409  # architecture not approved
    assert client.post(f"/projects/{project.id}/development/approve").status_code == 409

    make_document(documents, project)
    client.post(f"/projects/{project.id}/development")  # runs right after the response in tests
    approved = client.post(f"/projects/{project.id}/development/approve")
    assert approved.status_code == 200 and approved.json()["build"]["approved_at"] is not None
    assert client.post(f"/projects/{uuid4()}/development/approve").status_code == 404
