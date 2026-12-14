"""In-memory stand-ins for the repositories and the agents. No database or model needed."""

from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import UUID, uuid4

from khaord.application.model import WebSource
from khaord.application.requirements import Analysis, DraftRequirement, QuestionRound
from khaord.application.research import ResearchFindings
from khaord.domain.clarification import Clarification
from khaord.domain.project import Project, ProjectStatus
from khaord.domain.requirement_set import RequirementSet, RequirementSetStatus
from khaord.domain.research_report import ResearchReport
from khaord.domain.run import Run


class _Store:
    def __init__(self) -> None:
        self.rows: dict[UUID, object] = {}

    def add(self, item):
        self.rows[item.id] = item
        return item

    def save(self, item):
        self.rows[item.id] = item
        return item

    def get_by_id(self, item_id: UUID):
        return self.rows.get(item_id)


class Projects(_Store):
    def list_by_user(self, user_id: UUID) -> list[Project]:
        return [p for p in self.rows.values() if p.user_id == user_id]

    def delete(self, project_id: UUID) -> None:
        self.rows.pop(project_id, None)


class Runs(_Store):
    def list_by_project(self, project_id: UUID) -> list[Run]:
        return sorted((r for r in self.rows.values() if r.project_id == project_id), key=lambda r: r.created_at, reverse=True)

    def get_by_requirement_set(self, requirement_set_id: UUID) -> Run | None:
        return next((r for r in self.rows.values() if r.requirement_set_id == requirement_set_id), None)


class Sets(_Store):
    def list_by_project(self, project_id: UUID) -> list[RequirementSet]:
        return sorted((s for s in self.rows.values() if s.project_id == project_id), key=lambda s: s.version, reverse=True)


class Clarifications(_Store):
    def list_by_run(self, run_id: UUID) -> list[Clarification]:
        return sorted((c for c in self.rows.values() if c.run_id == run_id), key=lambda c: c.round)


DRAFT = Analysis(
    requirements=[
        DraftRequirement("Reserva de canchas", "El sistema debe permitir reservar canchas.", "alta", ["Se ve el horario libre"]),
        DraftRequirement("Ranking", "El sistema debe mostrar el ranking ELO.", "media", ["Se actualiza tras cada partido"]),
    ],
    out_of_scope=["Pagos en línea"],
)
QUESTIONS = Analysis(questions=["¿Quién usa la app?", "¿Hay pagos?"])


class ScriptedAnalyst:
    """Returns the analyses it was given, in order, and records each call."""

    def __init__(self, *answers: Analysis) -> None:
        self._answers = list(answers)
        self.calls: list[dict] = []

    def analyze(self, idea: str, rounds: Sequence[QuestionRound], *, must_conclude: bool, feedback: str | None = None) -> Analysis:
        self.calls.append({"idea": idea, "rounds": list(rounds), "must_conclude": must_conclude, "feedback": feedback})
        return self._answers.pop(0)


def make_project(projects: Projects, user_id: UUID) -> Project:
    now = datetime.now(timezone.utc)
    return projects.add(
        Project(
            id=uuid4(),
            user_id=user_id,
            name="Torneos",
            idea_description="App para torneos de pádel",
            status=ProjectStatus.DRAFT,
            settings={},
            created_at=now,
            updated_at=now,
        )
    )


class Reports(_Store):
    def list_by_project(self, project_id: UUID) -> list[ResearchReport]:
        return sorted((r for r in self.rows.values() if r.project_id == project_id), key=lambda r: r.version, reverse=True)


FINDINGS = ResearchFindings(
    content={
        "summary": "Hay varias apps de reservas; ninguna tiene ranking.",
        "similar_products": [{"name": "HayCancha", "url": "https://www.haycancha.app/", "description": "Reservas", "takeaway": "Pago en línea"}],
        "technologies": [{"name": "PostgreSQL", "category": "base de datos", "reason": "Reservas con horarios"}],
        "risks": [{"title": "Datos personales", "description": "Guarda teléfonos", "mitigation": "Política de privacidad"}],
    },
    sources=[WebSource("HayCancha", "https://www.haycancha.app/")],
    searched_web=True,
)


class ScriptedResearcher:
    """Returns the same findings every time and records each call."""

    def __init__(self, findings: ResearchFindings = FINDINGS) -> None:
        self._findings = findings
        self.calls: list[dict] = []

    def research(self, idea: str, requirements: Sequence[dict]) -> ResearchFindings:
        self.calls.append({"idea": idea, "requirements": list(requirements)})
        return self._findings


def make_requirement_set(sets: Sets, project: Project, status: RequirementSetStatus) -> RequirementSet:
    now = datetime.now(timezone.utc)
    return sets.add(
        RequirementSet(
            id=uuid4(),
            project_id=project.id,
            version=len(sets.list_by_project(project.id)) + 1,
            items=[{"code": "RF-01", "kind": "requirement", "title": "Reserva de canchas", "description": "Reservar", "priority": "alta", "acceptance_criteria": []}],
            status=status,
            approved_by_user_id=project.user_id if status is RequirementSetStatus.APPROVED else None,
            approved_at=now if status is RequirementSetStatus.APPROVED else None,
            created_at=now,
            updated_at=now,
        )
    )
