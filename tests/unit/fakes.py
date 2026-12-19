"""In-memory stand-ins for the repositories and the agents. No database or model needed."""

from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import UUID, uuid4

from khaord.application.model import WebSource
from khaord.application.requirements import Analysis, DraftRequirement, QuestionRound
from khaord.application.architecture import ArchitecturePlan
from khaord.application.development import Brief, CodePlan, PlannedFile, WrittenFile
from khaord.application.exceptions import ModelUnavailable
from khaord.application.qa import QaReport
from khaord.application.research import ResearchFindings
from khaord.domain.architecture import ArchitectureDocument
from khaord.domain.clarification import Clarification
from khaord.domain.code_build import CodeBuild, CodeBuildStatus
from khaord.domain.project import Project, ProjectStatus
from khaord.domain.qa_review import QaReview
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


class Documents(_Store):
    def list_by_project(self, project_id: UUID) -> list[ArchitectureDocument]:
        return sorted((d for d in self.rows.values() if d.project_id == project_id), key=lambda d: d.version, reverse=True)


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

    def research(self, idea: str, requirements: Sequence[dict], note: str = "") -> ResearchFindings:
        self.calls.append({"idea": idea, "requirements": list(requirements), "note": note})
        return self._findings


PLAN = ArchitecturePlan(
    content={
        "summary": "Una app de torneos con sesiones y ranking.",
        "stack": [{"name": "PostgreSQL", "role": "base de datos", "reason": "Horarios"}],
        "screens": [{"name": "Torneos", "purpose": "Crear un torneo", "covers": ["RF-01"]}],
        "entities": [],
        "endpoints": [{"method": "POST", "path": "/tournaments", "purpose": "Crea un torneo", "auth": True}],
        "decisions": [{"title": "Sin pagos", "choice": "Fuera del plano", "reason": "Está fuera de alcance"}],
    }
)


class ScriptedArchitect:
    """Returns the same plan every time and records each call."""

    def __init__(self, plan: ArchitecturePlan = PLAN) -> None:
        self._plan = plan
        self.calls: list[dict] = []

    def design(self, idea: str, requirements: Sequence[dict], research: dict, note: str = "") -> ArchitecturePlan:
        self.calls.append({"idea": idea, "requirements": list(requirements), "research": research, "note": note})
        return self._plan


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


class Builds(_Store):
    def list_by_project(self, project_id: UUID) -> list[CodeBuild]:
        return sorted((b for b in self.rows.values() if b.project_id == project_id), key=lambda b: b.version, reverse=True)


def make_document(documents: Documents, project: Project, *, approved: bool = True) -> ArchitectureDocument:
    """An architecture, confirmed by default since code is only written from one."""
    return documents.add(
        ArchitectureDocument(
            id=uuid4(),
            project_id=project.id,
            research_report_id=None,
            version=len(documents.list_by_project(project.id)) + 1,
            content=PLAN.content,
            created_at=datetime.now(timezone.utc),
            approved_at=datetime.now(timezone.utc) if approved else None,
        )
    )


CODE_PLAN = CodePlan(
    summary="Una app de torneos con Express y React.",
    files=[
        PlannedFile("backend/db.js", "Conexión a la base"),
        PlannedFile("backend/server.js", "Servidor Express", depends_on=["backend/db.js"]),
    ],
    run_steps=["cd backend && npm install && npm start"],
)


class ScriptedDeveloper:
    """Plans CODE_PLAN and writes `// <path>` for each file. `fail_on` makes that file fail."""

    def __init__(self, plan: CodePlan = CODE_PLAN, fail_on: str | None = None, revise_plan: CodePlan | None = None) -> None:
        self._plan = plan
        self._fail_on = fail_on
        self._revise_plan = revise_plan
        self.briefs: list[Brief] = []
        self.written: list[tuple[str, dict]] = []

    def plan(self, brief: Brief) -> CodePlan:
        self.briefs.append(brief)
        if brief.revise and self._revise_plan is not None:
            return self._revise_plan
        return self._plan

    def write(self, brief: Brief, plan: CodePlan, file: PlannedFile, written: dict[str, str]) -> WrittenFile:
        if file.path == self._fail_on:
            raise ModelUnavailable("quota")
        self.written.append((file.path, dict(written)))
        return WrittenFile(content=f"// {file.path}\n", model="gemini/test")


class Reviews(_Store):
    def list_by_project(self, project_id: UUID) -> list[QaReview]:
        return sorted((r for r in self.rows.values() if r.project_id == project_id), key=lambda r: r.version, reverse=True)


def make_build(builds: Builds, project: Project, status: CodeBuildStatus = CodeBuildStatus.COMPLETED, files: list | None = None) -> CodeBuild:
    now = datetime.now(timezone.utc)
    return builds.add(
        CodeBuild(
            id=uuid4(),
            project_id=project.id,
            architecture_document_id=None,
            version=len(builds.list_by_project(project.id)) + 1,
            status=status,
            plan={"summary": "App"},
            files=[{"path": "src/App.jsx", "content": "export default 1\n", "model": "gemini/test"}] if files is None else files,
            error_message=None,
            created_at=now,
            updated_at=now,
            finished_at=now if status is not CodeBuildStatus.RUNNING else None,
        )
    )


REVIEW = QaReport(
    content={
        "summary": "Cumple lo central.",
        "verdict": "aprobar",
        "checks": [{"requirement": "RF-01 Reserva de canchas", "status": "cumple", "note": "Hay formulario"}],
        "findings": [],
        "model": "gemini/test",
    }
)


class ScriptedReviewer:
    """Returns the same review every time and records the files it read."""

    def __init__(self, report: QaReport = REVIEW) -> None:
        self._report = report
        self.calls: list[dict] = []

    def review(self, idea: str, requirements: Sequence[dict], files: Sequence[dict]) -> QaReport:
        self.calls.append({"idea": idea, "requirements": list(requirements), "files": list(files)})
        return self._report
