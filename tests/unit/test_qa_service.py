from uuid import uuid4

import pytest

from khaord.application.exceptions import QaNotReady, ResourceNotFound
from khaord.application.qa import QaService
from khaord.domain.code_build import CodeBuildStatus
from khaord.domain.requirement_set import RequirementSetStatus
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


@pytest.fixture
def setup():
    projects, sets, builds, reviews, reviewer = Projects(), Sets(), Builds(), Reviews(), ScriptedReviewer()
    service = QaService(projects, sets, builds, reviews, reviewer)
    user_id = uuid4()
    project = make_project(projects, user_id)
    return service, sets, builds, reviewer, user_id, project


def test_the_review_waits_for_approved_requirements(setup) -> None:
    service, sets, builds, reviewer, user_id, project = setup
    make_build(builds, project)

    with pytest.raises(QaNotReady):
        service.review(user_id, project.id)
    make_requirement_set(sets, project, RequirementSetStatus.PENDING_APPROVAL)
    with pytest.raises(QaNotReady):
        service.review(user_id, project.id)
    assert reviewer.calls == []


def test_the_review_waits_for_a_finished_build_with_files(setup) -> None:
    service, sets, builds, reviewer, user_id, project = setup
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)

    with pytest.raises(QaNotReady):
        service.review(user_id, project.id)
    make_build(builds, project, CodeBuildStatus.RUNNING)
    make_build(builds, project, CodeBuildStatus.FAILED)
    make_build(builds, project, CodeBuildStatus.COMPLETED, files=[])
    with pytest.raises(QaNotReady):
        service.review(user_id, project.id)
    assert reviewer.calls == []


def test_the_review_reads_the_newest_finished_build_and_saves_versions(setup) -> None:
    service, sets, builds, reviewer, user_id, project = setup
    requirements = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_build(builds, project, files=[{"path": "old.js", "content": "1", "model": "m"}])
    finished = make_build(builds, project, files=[{"path": "new.js", "content": "2", "model": "m"}])
    make_build(builds, project, CodeBuildStatus.RUNNING)  # a correction still being written

    first = service.review(user_id, project.id)
    second = service.review(user_id, project.id)

    assert reviewer.calls[0]["idea"] == project.idea_description
    assert reviewer.calls[0]["requirements"] == requirements.items
    assert [f["path"] for f in reviewer.calls[0]["files"]] == ["new.js"]
    assert first.code_build_id == finished.id
    assert first.content["verdict"] == "aprobar"
    assert (first.version, second.version) == (1, 2)
    assert service.get_review(user_id, project.id) == second


def test_there_is_no_review_until_the_agent_runs(setup) -> None:
    service, _sets, _builds, _reviewer, user_id, project = setup

    assert service.get_review(user_id, project.id) is None


def test_another_persons_project_is_not_found(setup) -> None:
    service, sets, builds, reviewer, _user_id, project = setup
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_build(builds, project)

    with pytest.raises(ResourceNotFound):
        service.review(uuid4(), project.id)
    with pytest.raises(ResourceNotFound):
        service.get_review(uuid4(), project.id)
    with pytest.raises(ResourceNotFound):
        service.review(project.user_id, uuid4())
    assert reviewer.calls == []
