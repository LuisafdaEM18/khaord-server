from uuid import uuid4

import pytest

from khaord.application.architecture import ArchitectureService
from khaord.application.exceptions import ArchitectureNotReady, ResourceNotFound
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.research_report import ResearchReport
from tests.unit.fakes import (
    Documents,
    Projects,
    Reports,
    ScriptedArchitect,
    Sets,
    make_project,
    make_requirement_set,
)

USER = uuid4()


def make_report(reports: Reports, project, requirement_set, *, approved: bool = True) -> ResearchReport:
    """A research report, confirmed by default since the architecture only starts from one."""
    from datetime import datetime, timezone

    return reports.add(
        ResearchReport(
            id=uuid4(),
            project_id=project.id,
            requirement_set_id=requirement_set.id,
            version=1,
            content={"summary": "Hay apps de torneos.", "technologies": [], "risks": []},
            sources=[],
            searched_web=True,
            created_at=datetime.now(timezone.utc),
            approved_at=datetime.now(timezone.utc) if approved else None,
        )
    )


@pytest.fixture
def parts():
    projects, sets, reports, documents, architect = Projects(), Sets(), Reports(), Documents(), ScriptedArchitect()
    service = ArchitectureService(projects, sets, reports, documents, architect)
    return service, projects, sets, reports, architect


def test_needs_approved_requirements_and_a_report(parts) -> None:
    service, projects, sets, reports, architect = parts
    project = make_project(projects, USER)

    with pytest.raises(ArchitectureNotReady):
        service.design(USER, project.id)

    make_requirement_set(sets, project, RequirementSetStatus.PENDING_APPROVAL)
    with pytest.raises(ArchitectureNotReady):
        service.design(USER, project.id)

    approved = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    with pytest.raises(ArchitectureNotReady):
        service.design(USER, project.id)
    assert architect.calls == []

    make_report(reports, project, approved)
    document = service.design(USER, project.id)
    assert document.version == 1
    assert document.research_report_id is not None
    assert architect.calls[0]["requirements"] == approved.items


def test_saves_a_new_version_from_the_latest_report(parts) -> None:
    service, projects, sets, reports, architect = parts
    project = make_project(projects, USER)
    approved = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    report = make_report(reports, project, approved)

    assert service.get_document(USER, project.id) is None
    first = service.design(USER, project.id)
    second = service.design(USER, project.id)

    assert (first.version, second.version) == (1, 2)
    assert second.research_report_id == report.id
    assert second.content["screens"][0]["name"] == "Torneos"
    assert service.get_document(USER, project.id) == second
    assert architect.calls[0]["research"]["summary"] == "Hay apps de torneos."


def test_someone_elses_project_is_not_found(parts) -> None:
    service, projects, sets, reports, _ = parts
    project = make_project(projects, USER)
    approved = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_report(reports, project, approved)

    with pytest.raises(ResourceNotFound):
        service.design(uuid4(), project.id)
    with pytest.raises(ResourceNotFound):
        service.get_document(uuid4(), project.id)
