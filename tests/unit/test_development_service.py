from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from khaord.application.development import README, CodePlan, DevelopmentService, PlannedFile
from khaord.application.exceptions import DevelopmentInProgress, DevelopmentNotReady, ResourceNotFound
from khaord.domain.code_build import CodeBuildStatus
from khaord.domain.requirement_set import RequirementSetStatus
from tests.unit.fakes import (
    Builds,
    Documents,
    Projects,
    ScriptedDeveloper,
    Sets,
    make_document,
    make_project,
    make_requirement_set,
)

USER = uuid4()


def service_with(developer: ScriptedDeveloper | None = None):
    projects, sets, documents, builds = Projects(), Sets(), Documents(), Builds()
    developer = developer or ScriptedDeveloper()
    commits: list[int] = []
    service = DevelopmentService(projects, sets, documents, builds, developer, checkpoint=lambda: commits.append(1))
    return service, projects, sets, documents, builds, developer, commits


def ready_project(projects, sets, documents):
    project = make_project(projects, USER)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_document(documents, project)
    return project


def test_needs_approved_requirements_and_an_architecture() -> None:
    service, projects, sets, documents, *_ = service_with()
    project = make_project(projects, USER)

    with pytest.raises(DevelopmentNotReady):
        service.start(USER, project.id)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    with pytest.raises(DevelopmentNotReady):
        service.start(USER, project.id)


def test_start_saves_a_running_build_and_run_writes_every_file() -> None:
    service, projects, sets, documents, builds, developer, commits = service_with()
    project = ready_project(projects, sets, documents)

    started = service.start(USER, project.id, "  Usa SQLite  ")
    assert started.status is CodeBuildStatus.RUNNING and started.files == [] and started.version == 1
    assert commits  # committed before the background task reads it

    done = service.run(started.id)

    assert done.status is CodeBuildStatus.COMPLETED and done.finished_at is not None
    assert [f["path"] for f in done.files] == ["backend/db.js", "backend/server.js", README]
    assert done.files[0] == {"path": "backend/db.js", "content": "// backend/db.js\n", "model": "gemini/test"}
    assert "cd backend && npm install" in done.files[-1]["content"]
    assert done.plan["files"][1]["depends_on"] == ["backend/db.js"]
    assert developer.briefs[0].note == "Usa SQLite"
    # The second file saw the first one, so it can import it.
    assert developer.written[1] == ("backend/server.js", {"backend/db.js": "// backend/db.js\n"})
    assert len(commits) >= 4  # start, plan, one per file, end
    assert service.get_build(USER, project.id) == done


def test_a_revision_rewrites_only_the_planned_files_and_keeps_the_rest() -> None:
    revise = CodePlan(
        "Corrige la validación.",
        [PlannedFile("backend/server.js", "Valida la reserva", depends_on=["backend/db.js"])],
        ["npm start"],
    )
    service, projects, sets, documents, _builds, developer, _commits = service_with(ScriptedDeveloper(revise_plan=revise))
    project = ready_project(projects, sets, documents)

    service.run(service.start(USER, project.id).id)
    done = service.run(service.start(USER, project.id, "RF-01 no cumple: valida la fecha", revise=True).id)

    assert developer.briefs[1].revise is True
    assert developer.briefs[1].note == "RF-01 no cumple: valida la fecha"
    assert any(path == "backend/db.js" for path, _content, _model in developer.briefs[1].previous)
    assert [file["path"] for file in done.files] == ["backend/server.js", "backend/db.js", README]
    kept = next(file for file in done.files if file["path"] == "backend/db.js")
    assert kept["content"] == "// backend/db.js\n" and kept["model"] == "gemini/test"
    assert done.files[0]["content"] == "// backend/server.js\n"
    readme_text = done.files[-1]["content"]
    assert "Valida la reserva" in readme_text and "Se conserva de la versión anterior." in readme_text
    assert developer.written[-1][1]["backend/db.js"] == "// backend/db.js\n"


def test_one_build_at_a_time_and_a_new_version_after() -> None:
    service, projects, sets, documents, *_ = service_with()
    project = ready_project(projects, sets, documents)

    first = service.start(USER, project.id)
    with pytest.raises(DevelopmentInProgress):
        service.start(USER, project.id)
    service.run(first.id)
    assert service.start(USER, project.id).version == 2


def test_a_failure_is_saved_with_the_files_written_so_far() -> None:
    service, projects, sets, documents, *_ = service_with(ScriptedDeveloper(fail_on="backend/server.js"))
    project = ready_project(projects, sets, documents)

    failed = service.run(service.start(USER, project.id).id)

    assert failed.status is CodeBuildStatus.FAILED
    assert failed.error_message == "quota"
    assert [f["path"] for f in failed.files] == ["backend/db.js"]


def test_a_build_left_running_by_a_restart_expires() -> None:
    service, projects, sets, documents, builds, *_ = service_with()
    project = ready_project(projects, sets, documents)
    build = service.start(USER, project.id)
    builds.save(replace(build, updated_at=datetime.now(timezone.utc) - timedelta(hours=1)))

    assert service.get_build(USER, project.id).status is CodeBuildStatus.FAILED
    assert service.start(USER, project.id).version == 2


def test_someone_elses_project_is_not_found() -> None:
    service, projects, sets, documents, *_ = service_with()
    project = ready_project(projects, sets, documents)

    with pytest.raises(ResourceNotFound):
        service.start(uuid4(), project.id)
    with pytest.raises(ResourceNotFound):
        service.get_build(uuid4(), project.id)
