from uuid import uuid4

import pytest

from khaord.application.exceptions import ResearchNotReady, ResourceNotFound
from khaord.application.research import ResearchService
from khaord.domain.requirement_set import RequirementSetStatus
from tests.unit.fakes import Projects, Reports, ScriptedResearcher, Sets, make_project, make_requirement_set

USER = uuid4()


@pytest.fixture
def parts():
    projects, sets, reports, researcher = Projects(), Sets(), Reports(), ScriptedResearcher()
    return ResearchService(projects, sets, reports, researcher), projects, sets, researcher


def test_needs_approved_requirements(parts) -> None:
    service, projects, sets, researcher = parts
    project = make_project(projects, USER)

    with pytest.raises(ResearchNotReady):
        service.research(USER, project.id)

    make_requirement_set(sets, project, RequirementSetStatus.PENDING_APPROVAL)
    with pytest.raises(ResearchNotReady):
        service.research(USER, project.id)
    assert researcher.calls == []


def test_saves_a_new_version_each_time(parts) -> None:
    service, projects, sets, researcher = parts
    project = make_project(projects, USER)
    approved = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)

    assert service.get_report(USER, project.id) is None
    first = service.research(USER, project.id)
    second = service.research(USER, project.id)

    assert (first.version, second.version) == (1, 2)
    assert second.requirement_set_id == approved.id
    assert second.sources == [{"title": "HayCancha", "url": "https://www.haycancha.app/"}]
    assert service.get_report(USER, project.id) == second
    assert researcher.calls[0] == {"idea": project.idea_description, "requirements": approved.items, "note": ""}


def test_someone_elses_project_is_not_found(parts) -> None:
    service, projects, sets, _ = parts
    project = make_project(projects, USER)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)

    with pytest.raises(ResourceNotFound):
        service.research(uuid4(), project.id)
    with pytest.raises(ResourceNotFound):
        service.get_report(uuid4(), project.id)
