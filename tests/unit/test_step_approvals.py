"""Each step's confirmation lives on the server, and the next step needs it."""

from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from khaord.application.architecture import ArchitectureService
from khaord.application.development import DevelopmentService
from khaord.application.exceptions import ArchitectureNotReady, DevelopmentNotReady, ResearchNotReady, ResourceNotFound
from khaord.application.research import ResearchService
from khaord.domain.requirement_set import RequirementSetStatus
from tests.unit.fakes import (
    Builds,
    Documents,
    Projects,
    Reports,
    ScriptedArchitect,
    ScriptedDeveloper,
    ScriptedResearcher,
    Sets,
    make_document,
    make_project,
    make_requirement_set,
)
from tests.unit.test_architecture_service import make_report

USER = uuid4()


def test_research_approval_is_saved_kept_and_reset_by_a_new_version() -> None:
    projects, sets, reports = Projects(), Sets(), Reports()
    service = ResearchService(projects, sets, reports, ScriptedResearcher())
    project = make_project(projects, USER)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)

    with pytest.raises(ResearchNotReady):
        service.approve(USER, project.id)
    assert service.research(USER, project.id).approved_at is None

    approved = service.approve(USER, project.id)
    assert approved.approved_at is not None
    assert service.approve(USER, project.id).approved_at == approved.approved_at  # repeating is harmless
    assert service.get_report(USER, project.id).approved_at == approved.approved_at

    assert service.research(USER, project.id).approved_at is None  # a new version starts unconfirmed
    with pytest.raises(ResourceNotFound):
        service.approve(uuid4(), project.id)


def test_architecture_needs_an_approved_report_and_can_be_approved() -> None:
    projects, sets, reports, documents = Projects(), Sets(), Reports(), Documents()
    service = ArchitectureService(projects, sets, reports, documents, ScriptedArchitect())
    project = make_project(projects, USER)
    requirements = make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    report = make_report(reports, project, requirements, approved=False)

    with pytest.raises(ArchitectureNotReady, match="Approve the research"):
        service.design(USER, project.id)
    with pytest.raises(ArchitectureNotReady):
        service.approve(USER, project.id)

    reports.save(replace(report, approved_at=datetime.now(timezone.utc)))
    document = service.design(USER, project.id)
    assert document.approved_at is None
    assert service.approve(USER, project.id).approved_at is not None


def test_development_needs_an_approved_architecture_and_a_finished_build_to_approve() -> None:
    projects, sets, documents, builds = Projects(), Sets(), Documents(), Builds()
    service = DevelopmentService(projects, sets, documents, builds, ScriptedDeveloper())
    project = make_project(projects, USER)
    make_requirement_set(sets, project, RequirementSetStatus.APPROVED)
    make_document(documents, project, approved=False)

    with pytest.raises(DevelopmentNotReady, match="Approve the architecture"):
        service.start(USER, project.id)

    make_document(documents, project)  # a newer, approved version
    build = service.start(USER, project.id)
    with pytest.raises(DevelopmentNotReady, match="Finish writing"):
        service.approve(USER, project.id)  # still running

    service.run(build.id)
    approved = service.approve(USER, project.id)
    assert approved.approved_at is not None
    assert service.get_build(USER, project.id).approved_at == approved.approved_at
