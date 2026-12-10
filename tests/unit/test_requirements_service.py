from uuid import uuid4

import pytest

from khaord.application.exceptions import (
    InvalidRequirementsInput,
    InvalidRequirementsState,
    ResourceNotFound,
)
from khaord.application.requirements import MAX_QUESTION_ROUNDS, RequirementsService, validate_items
from khaord.domain.project import ProjectStatus
from khaord.domain.requirement_set import RequirementSetStatus
from khaord.domain.run import RunStatus
from tests.unit.fakes import DRAFT, QUESTIONS, Clarifications, Projects, Runs, ScriptedAnalyst, Sets, make_project


def build(*answers):
    projects, runs, sets, clarifications = Projects(), Runs(), Sets(), Clarifications()
    analyst = ScriptedAnalyst(*answers)
    service = RequirementsService(projects, runs, sets, clarifications, analyst)
    user_id = uuid4()
    project = make_project(projects, user_id)
    return service, analyst, user_id, project, projects


def test_start_with_missing_information_pauses_for_answers() -> None:
    service, analyst, user_id, project, _ = build(QUESTIONS)

    state = service.start(user_id, project.id)

    assert state.questions == QUESTIONS.questions
    assert state.requirement_set is None
    assert state.run.status == RunStatus.WAITING_HUMAN
    assert state.run.current_step == "requirements_questions"
    assert analyst.calls[0]["idea"] == project.idea_description


def test_answers_lead_to_a_numbered_draft_waiting_for_approval() -> None:
    service, analyst, user_id, project, projects = build(QUESTIONS, DRAFT)
    run = service.start(user_id, project.id).run

    state = service.answer(user_id, run.id, ["Admin y jugadores", "  Sin pagos  "])

    items = state.requirement_set.items
    assert [i["code"] for i in items] == ["RF-01", "RF-02", "FA-01"]
    assert items[2]["kind"] == "out_of_scope"
    assert state.requirement_set.status == RequirementSetStatus.PENDING_APPROVAL
    assert state.run.current_step == "requirements_approval"
    assert analyst.calls[1]["rounds"][0].answers == ["Admin y jugadores", "Sin pagos"]
    assert projects.get_by_id(project.id).status == ProjectStatus.REQUIREMENTS_REVIEW


def test_the_agent_must_conclude_after_the_last_round_of_questions() -> None:
    service, analyst, user_id, project, _ = build(*([QUESTIONS] * MAX_QUESTION_ROUNDS), DRAFT)
    run = service.start(user_id, project.id).run
    for _ in range(MAX_QUESTION_ROUNDS - 1):
        service.answer(user_id, run.id, ["a", "b"])

    state = service.answer(user_id, run.id, ["a", "b"])

    assert analyst.calls[-1]["must_conclude"] is True
    assert state.requirement_set is not None


def test_answers_must_match_the_questions() -> None:
    service, _, user_id, project, _ = build(QUESTIONS)
    run = service.start(user_id, project.id).run

    with pytest.raises(InvalidRequirementsInput):
        service.answer(user_id, run.id, ["solo una"])
    with pytest.raises(InvalidRequirementsInput):
        service.answer(user_id, run.id, ["ok", "   "])


def test_approving_completes_the_run_and_readies_the_project() -> None:
    service, _, user_id, project, projects = build(DRAFT)
    draft = service.start(user_id, project.id).requirement_set

    state = service.approve(user_id, draft.id)

    assert state.requirement_set.status == RequirementSetStatus.APPROVED
    assert state.requirement_set.approved_by_user_id == user_id
    assert state.run.status == RunStatus.COMPLETED
    assert projects.get_by_id(project.id).status == ProjectStatus.READY
    with pytest.raises(InvalidRequirementsState):
        service.approve(user_id, draft.id)


def test_rejecting_drafts_a_new_version_with_the_feedback() -> None:
    service, analyst, user_id, project, _ = build(DRAFT, DRAFT)
    first = service.start(user_id, project.id).requirement_set

    state = service.reject(user_id, first.id, "Agrega notificaciones por correo")

    assert state.requirement_set.version == 2
    assert analyst.calls[-1]["feedback"] == "Agrega notificaciones por correo"
    assert analyst.calls[-1]["must_conclude"] is True
    assert service.get_state(user_id, project.id).requirement_set.id == state.requirement_set.id


def test_editing_renumbers_and_validates_items() -> None:
    service, _, user_id, project, _ = build(DRAFT)
    draft = service.start(user_id, project.id).requirement_set

    state = service.edit(
        user_id,
        draft.id,
        [
            {"kind": "out_of_scope", "title": "App móvil"},
            {"title": "Ranking", "priority": "alta", "acceptance_criteria": ["Se ve en la portada"]},
        ],
    )

    assert [i["code"] for i in state.requirement_set.items] == ["FA-01", "RF-01"]
    with pytest.raises(InvalidRequirementsInput):
        service.edit(user_id, draft.id, [{"title": "Sin prioridad"}])


def test_another_users_project_is_not_found() -> None:
    service, _, _, project, _ = build(DRAFT)

    with pytest.raises(ResourceNotFound):
        service.start(uuid4(), project.id)


def test_a_second_start_while_waiting_is_rejected() -> None:
    service, _, user_id, project, _ = build(QUESTIONS)
    service.start(user_id, project.id)

    with pytest.raises(InvalidRequirementsState):
        service.start(user_id, project.id)


def test_validate_items_needs_at_least_one_requirement() -> None:
    with pytest.raises(InvalidRequirementsInput):
        validate_items([{"kind": "out_of_scope", "title": "Pagos"}])
