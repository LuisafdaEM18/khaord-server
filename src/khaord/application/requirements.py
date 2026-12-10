"""Requirements step: the agent reads the idea, asks what is missing, drafts requirements, and the
user approves, edits or rejects them. The run pauses in `waiting_human` whenever the user must act."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from khaord.application.exceptions import (
    InvalidRequirementsInput,
    InvalidRequirementsState,
    ResourceNotFound,
)
from khaord.application.ports import (
    ClarificationRepository,
    ProjectRepository,
    RequirementSetRepository,
    RunRepository,
)
from khaord.domain.clarification import Clarification
from khaord.domain.project import Project, ProjectStatus
from khaord.domain.requirement_set import RequirementSet, RequirementSetStatus
from khaord.domain.run import Run, RunStatus

STEP_QUESTIONS = "requirements_questions"
STEP_APPROVAL = "requirements_approval"
STEP_DONE = "requirements_done"

#: After this many rounds of questions the agent must draft requirements with reasonable assumptions.
MAX_QUESTION_ROUNDS = 2
PRIORITIES = ("alta", "media", "baja")
MAX_TEXT = 2000


@dataclass(frozen=True, slots=True)
class DraftRequirement:
    title: str
    description: str
    priority: str
    acceptance_criteria: list[str]


@dataclass(frozen=True, slots=True)
class QuestionRound:
    questions: list[str]
    answers: list[str]


@dataclass(frozen=True, slots=True)
class Analysis:
    """What the agent returns: either questions for the user, or the requirements."""

    questions: list[str] = field(default_factory=list)
    requirements: list[DraftRequirement] = field(default_factory=list)
    out_of_scope: list[str] = field(default_factory=list)


class RequirementsAnalyst(Protocol):
    """The requirements agent, seen from the application."""

    def analyze(
        self,
        idea: str,
        rounds: Sequence[QuestionRound],
        *,
        must_conclude: bool,
        feedback: str | None = None,
    ) -> Analysis: ...


@dataclass(frozen=True, slots=True)
class RequirementsState:
    """Where a project's requirements stand, for the API and the web client."""

    run: Run | None
    questions: list[str] | None
    requirement_set: RequirementSet | None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _items(analysis: Analysis) -> list[dict[str, Any]]:
    """Requirement set items with stable codes: RF-01… for requirements, FA-01… for out of scope."""
    items: list[dict[str, Any]] = [
        {
            "code": f"RF-{i:02d}",
            "kind": "requirement",
            "title": r.title,
            "description": r.description,
            "priority": r.priority,
            "acceptance_criteria": list(r.acceptance_criteria),
        }
        for i, r in enumerate(analysis.requirements, start=1)
    ]
    items += [
        {
            "code": f"FA-{i:02d}",
            "kind": "out_of_scope",
            "title": text,
            "description": "",
            "priority": None,
            "acceptance_criteria": [],
        }
        for i, text in enumerate(analysis.out_of_scope, start=1)
    ]
    return items


def _clean_text(value: Any, label: str, *, required: bool = True) -> str:
    if not isinstance(value, str):
        raise InvalidRequirementsInput(f"{label} must be text")
    text = value.strip()
    if required and not text:
        raise InvalidRequirementsInput(f"{label} must not be empty")
    if len(text) > MAX_TEXT:
        raise InvalidRequirementsInput(f"{label} is too long")
    return text


def validate_items(items: Sequence[Any]) -> list[dict[str, Any]]:
    """Check edited items and renumber their codes in order."""
    if not items:
        raise InvalidRequirementsInput("At least one requirement is needed")
    clean: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            raise InvalidRequirementsInput("Each item must be an object")
        kind = item.get("kind", "requirement")
        if kind not in ("requirement", "out_of_scope"):
            raise InvalidRequirementsInput("kind must be 'requirement' or 'out_of_scope'")
        title = _clean_text(item.get("title"), "title")
        description = _clean_text(item.get("description", ""), "description", required=False)
        if kind == "requirement":
            priority = item.get("priority")
            if priority not in PRIORITIES:
                raise InvalidRequirementsInput("priority must be alta, media or baja")
            criteria = item.get("acceptance_criteria", [])
            if not isinstance(criteria, list):
                raise InvalidRequirementsInput("acceptance_criteria must be a list")
            criteria = [_clean_text(c, "acceptance criterion") for c in criteria]
        else:
            priority, criteria = None, []
        clean.append(
            {
                "kind": kind,
                "title": title,
                "description": description,
                "priority": priority,
                "acceptance_criteria": criteria,
            }
        )
    if not any(i["kind"] == "requirement" for i in clean):
        raise InvalidRequirementsInput("At least one requirement is needed")

    counters = {"requirement": 0, "out_of_scope": 0}
    prefix = {"requirement": "RF", "out_of_scope": "FA"}
    for item in clean:
        counters[item["kind"]] += 1
        item["code"] = f"{prefix[item['kind']]}-{counters[item['kind']]:02d}"
    return [{"code": i["code"], **{k: v for k, v in i.items() if k != "code"}} for i in clean]


class RequirementsService:
    def __init__(
        self,
        projects: ProjectRepository,
        runs: RunRepository,
        requirement_sets: RequirementSetRepository,
        clarifications: ClarificationRepository,
        analyst: RequirementsAnalyst,
    ) -> None:
        self._projects = projects
        self._runs = runs
        self._sets = requirement_sets
        self._clarifications = clarifications
        self._analyst = analyst

    # ---- queries -------------------------------------------------------------------------------

    def get_state(self, user_id: UUID, project_id: UUID) -> RequirementsState:
        project = self._own_project(user_id, project_id)
        runs = self._runs.list_by_project(project.id)
        run = runs[0] if runs else None
        sets = self._sets.list_by_project(project.id)
        current_set = sets[0] if sets else None
        return RequirementsState(run=run, questions=self._pending_questions(run), requirement_set=current_set)

    # ---- commands ------------------------------------------------------------------------------

    def start(self, user_id: UUID, project_id: UUID) -> RequirementsState:
        """Analyse the project's idea. Fails if a previous analysis is still waiting for the user."""
        project = self._own_project(user_id, project_id)
        runs = self._runs.list_by_project(project.id)
        if runs and runs[0].status in (RunStatus.RUNNING, RunStatus.WAITING_HUMAN):
            raise InvalidRequirementsState("An analysis for this project is already in progress")

        now = _now()
        run = self._runs.add(
            Run(
                id=uuid4(),
                project_id=project.id,
                requirement_set_id=None,
                thread_id=None,
                status=RunStatus.RUNNING,
                current_step=STEP_QUESTIONS,
                error_message=None,
                started_at=now,
                finished_at=None,
                created_at=now,
                updated_at=now,
            )
        )
        analysis = self._analyst.analyze(project.idea_description, [], must_conclude=False)
        return self._apply(project, run, analysis, round_number=1)

    def answer(self, user_id: UUID, run_id: UUID, answers: Sequence[str]) -> RequirementsState:
        run, project = self._own_run(user_id, run_id)
        if run.status != RunStatus.WAITING_HUMAN or run.current_step != STEP_QUESTIONS:
            raise InvalidRequirementsState("This run is not waiting for answers")
        rounds = self._clarifications.list_by_run(run.id)
        pending = rounds[-1]
        if len(answers) != len(pending.questions):
            raise InvalidRequirementsInput(f"Expected {len(pending.questions)} answers")
        clean = [_clean_text(a, "answer") for a in answers]
        self._clarifications.save(replace(pending, answers=clean, answered_at=_now()))

        history = [QuestionRound(c.questions, c.answers or []) for c in rounds[:-1]]
        history.append(QuestionRound(pending.questions, clean))
        analysis = self._analyst.analyze(
            project.idea_description,
            history,
            must_conclude=len(history) >= MAX_QUESTION_ROUNDS,
        )
        run = self._runs.save(replace(run, status=RunStatus.RUNNING, updated_at=_now()))
        return self._apply(project, run, analysis, round_number=len(history) + 1)

    def approve(self, user_id: UUID, requirement_set_id: UUID) -> RequirementsState:
        current, project, run = self._pending_set(user_id, requirement_set_id)
        now = _now()
        approved = self._sets.save(
            replace(
                current,
                status=RequirementSetStatus.APPROVED,
                approved_by_user_id=user_id,
                approved_at=now,
                updated_at=now,
            )
        )
        if run is not None:
            run = self._runs.save(
                replace(
                    run,
                    status=RunStatus.COMPLETED,
                    current_step=STEP_DONE,
                    finished_at=now,
                    updated_at=now,
                )
            )
        self._projects.save(replace(project, status=ProjectStatus.READY, updated_at=now))
        return RequirementsState(run=run, questions=None, requirement_set=approved)

    def edit(self, user_id: UUID, requirement_set_id: UUID, items: Sequence[Any]) -> RequirementsState:
        current, _project, run = self._pending_set(user_id, requirement_set_id)
        edited = self._sets.save(replace(current, items=validate_items(items), updated_at=_now()))
        return RequirementsState(run=run, questions=None, requirement_set=edited)

    def reject(self, user_id: UUID, requirement_set_id: UUID, feedback: str) -> RequirementsState:
        """Discard this version and ask the agent for a new one that takes the feedback into account."""
        current, project, run = self._pending_set(user_id, requirement_set_id)
        if run is None:
            raise InvalidRequirementsState("This requirement set has no analysis to redo")
        note = _clean_text(feedback, "feedback")
        self._sets.save(replace(current, status=RequirementSetStatus.SUPERSEDED, updated_at=_now()))

        history = [QuestionRound(c.questions, c.answers or []) for c in self._clarifications.list_by_run(run.id)]
        analysis = self._analyst.analyze(project.idea_description, history, must_conclude=True, feedback=note)
        run = self._runs.save(replace(run, status=RunStatus.RUNNING, updated_at=_now()))
        return self._apply(project, run, analysis, round_number=len(history) + 1)

    # ---- helpers -------------------------------------------------------------------------------

    def _apply(self, project: Project, run: Run, analysis: Analysis, *, round_number: int) -> RequirementsState:
        """Store what the agent returned and pause the run for the user."""
        now = _now()
        if analysis.questions and not analysis.requirements:
            self._clarifications.add(
                Clarification(
                    id=uuid4(),
                    run_id=run.id,
                    round=round_number,
                    questions=list(analysis.questions),
                    answers=None,
                    created_at=now,
                    answered_at=None,
                )
            )
            run = self._runs.save(
                replace(run, status=RunStatus.WAITING_HUMAN, current_step=STEP_QUESTIONS, updated_at=now)
            )
            return RequirementsState(run=run, questions=list(analysis.questions), requirement_set=None)

        previous = self._sets.list_by_project(project.id)
        new_set = self._sets.add(
            RequirementSet(
                id=uuid4(),
                project_id=project.id,
                version=(previous[0].version + 1) if previous else 1,
                items=_items(analysis),
                status=RequirementSetStatus.PENDING_APPROVAL,
                approved_by_user_id=None,
                approved_at=None,
                created_at=now,
                updated_at=now,
            )
        )
        run = self._runs.save(
            replace(
                run,
                requirement_set_id=new_set.id,
                status=RunStatus.WAITING_HUMAN,
                current_step=STEP_APPROVAL,
                updated_at=now,
            )
        )
        self._projects.save(replace(project, status=ProjectStatus.REQUIREMENTS_REVIEW, updated_at=now))
        return RequirementsState(run=run, questions=None, requirement_set=new_set)

    def _pending_questions(self, run: Run | None) -> list[str] | None:
        if run is None or run.status != RunStatus.WAITING_HUMAN or run.current_step != STEP_QUESTIONS:
            return None
        rounds = self._clarifications.list_by_run(run.id)
        return list(rounds[-1].questions) if rounds else None

    def _own_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = self._projects.get_by_id(project_id)
        if project is None or project.user_id != user_id:
            raise ResourceNotFound("Project not found")
        return project

    def _own_run(self, user_id: UUID, run_id: UUID) -> tuple[Run, Project]:
        run = self._runs.get_by_id(run_id)
        if run is None:
            raise ResourceNotFound("Run not found")
        try:
            project = self._own_project(user_id, run.project_id)
        except ResourceNotFound:
            raise ResourceNotFound("Run not found") from None
        return run, project

    def _pending_set(self, user_id: UUID, requirement_set_id: UUID) -> tuple[RequirementSet, Project, Run | None]:
        current = self._sets.get_by_id(requirement_set_id)
        if current is None:
            raise ResourceNotFound("Requirement set not found")
        try:
            project = self._own_project(user_id, current.project_id)
        except ResourceNotFound:
            raise ResourceNotFound("Requirement set not found") from None
        if current.status != RequirementSetStatus.PENDING_APPROVAL:
            raise InvalidRequirementsState("Only a requirement set waiting for approval can change")
        return current, project, self._runs.get_by_requirement_set(current.id)
