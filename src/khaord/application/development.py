"""Development step: from the latest architecture, the agent plans the files of a small app and
writes them one by one.

Writing takes minutes, so it runs in the background: `start` saves a build in `running`, and `run`
(called after the response) plans, writes and saves each file as it goes, so the client can show
progress. Each run saves a new version; the newest one is the project's code.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from khaord.application.exceptions import DevelopmentInProgress, DevelopmentNotReady, ResourceNotFound
from khaord.application.ports import (
    ArchitectureRepository,
    CodeBuildRepository,
    ProjectRepository,
    RequirementSetRepository,
)
from khaord.domain.code_build import CodeBuild, CodeBuildStatus
from khaord.domain.project import Project
from khaord.domain.requirement_set import RequirementSetStatus

#: A build that has not saved progress for this long was cut off (e.g. the server restarted).
STALE_AFTER = timedelta(minutes=15)
README = "README.md"


@dataclass(frozen=True, slots=True)
class PlannedFile:
    path: str
    purpose: str
    depends_on: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CodePlan:
    summary: str
    files: list[PlannedFile]
    run_steps: list[str]


@dataclass(frozen=True, slots=True)
class WrittenFile:
    content: str
    model: str


@dataclass(frozen=True, slots=True)
class Brief:
    """What every call of the agent reads about the project.

    `revise` is a correction of code that already exists. `previous` is that version:
    `(path, content, model)` for every file except the README.
    """

    idea: str
    requirements: Sequence[dict[str, Any]]
    architecture: dict[str, Any]
    note: str = ""
    revise: bool = False
    previous: tuple[tuple[str, str, str], ...] = ()


class Developer(Protocol):
    """The development agent, seen from the application."""

    def plan(self, brief: Brief) -> CodePlan: ...

    def write(self, brief: Brief, plan: CodePlan, file: PlannedFile, written: dict[str, str]) -> WrittenFile: ...


def _now() -> datetime:
    return datetime.now(timezone.utc)


def readme(project_name: str, plan: CodePlan) -> str:
    """The README is written from the plan, so it costs no model call."""
    steps = "\n".join(f"{i}. `{step}`" for i, step in enumerate(plan.run_steps, start=1)) or "Revisa cada carpeta."
    files = "\n".join(f"- `{f.path}`: {f.purpose}" for f in plan.files)
    return (
        f"# {project_name}\n\n{plan.summary}\n\n"
        f"## Cómo ejecutarlo\n\n{steps}\n\n"
        f"## Archivos\n\n{files}\n\n"
        "---\nCódigo generado por el agente de desarrollo de KHAORD. Revísalo antes de usarlo en producción.\n"
    )


class DevelopmentService:
    def __init__(
        self,
        projects: ProjectRepository,
        requirement_sets: RequirementSetRepository,
        documents: ArchitectureRepository,
        builds: CodeBuildRepository,
        developer: Developer,
        checkpoint: Callable[[], None] = lambda: None,
    ) -> None:
        """`checkpoint` makes saved progress visible to other requests (a commit, in the background)."""
        self._projects = projects
        self._sets = requirement_sets
        self._documents = documents
        self._builds = builds
        self._developer = developer
        self._checkpoint = checkpoint

    def get_build(self, user_id: UUID, project_id: UUID) -> CodeBuild | None:
        project = self._own_project(user_id, project_id)
        builds = self._builds.list_by_project(project.id)
        return self._expire_if_stale(builds[0]) if builds else None

    def approve(self, user_id: UUID, project_id: UUID) -> CodeBuild:
        """Confirm the latest finished build. Repeating is harmless."""
        project = self._own_project(user_id, project_id)
        builds = self._builds.list_by_project(project.id)
        latest = self._expire_if_stale(builds[0]) if builds else None
        if latest is None or latest.status is not CodeBuildStatus.COMPLETED:
            raise DevelopmentNotReady("Finish writing the code before approving it")
        if latest.approved_at is not None:
            return latest
        return self._save(latest, approved_at=_now())

    def start(self, user_id: UUID, project_id: UUID, note: str = "", *, revise: bool = False) -> CodeBuild:
        """Save a new build in `running`. The caller then runs `run(build.id)` in the background.

        `revise` corrects the latest finished version: the agent rewrites only what the note asks
        for, and the rest of the files are copied across.
        """
        project = self._own_project(user_id, project_id)
        sets = self._sets.list_by_project(project.id)
        if not sets or sets[0].status is not RequirementSetStatus.APPROVED:
            raise DevelopmentNotReady("Approve the requirements before writing code")
        documents = self._documents.list_by_project(project.id)
        if not documents:
            raise DevelopmentNotReady("Design the architecture before writing code")
        if documents[0].approved_at is None:
            raise DevelopmentNotReady("Approve the architecture before writing code")

        previous = self._builds.list_by_project(project.id)
        if previous and self._expire_if_stale(previous[0]).status is CodeBuildStatus.RUNNING:
            raise DevelopmentInProgress("The development agent is already writing this project")

        now = _now()
        build = self._builds.add(
            CodeBuild(
                id=uuid4(),
                project_id=project.id,
                architecture_document_id=documents[0].id,
                version=previous[0].version + 1 if previous else 1,
                status=CodeBuildStatus.RUNNING,
                plan={"note": note.strip(), "revise": revise},
                files=[],
                error_message=None,
                created_at=now,
                updated_at=now,
                finished_at=None,
            )
        )
        self._checkpoint()
        return build

    def run(self, build_id: UUID) -> CodeBuild:
        """Plan and write every file, saving after each one. Never raises: a failure is saved."""
        build = self._builds.get_by_id(build_id)
        if build is None or build.status is not CodeBuildStatus.RUNNING:
            raise ResourceNotFound("Build not found or not running")
        try:
            brief = self._brief(build)
            plan = self._developer.plan(brief)
            build = self._save(build, plan=_plan_dict(plan, brief.note, brief.revise))

            written: dict[str, str] = {path: content for path, content, _model in brief.previous} if brief.revise else {}
            for planned in plan.files:
                result = self._developer.write(brief, plan, planned, written)
                written[planned.path] = result.content
                build = self._save(
                    build,
                    files=[*build.files, {"path": planned.path, "content": result.content, "model": result.model}],
                )

            kept = [
                {"path": path, "content": content, "model": model}
                for path, content, model in brief.previous
                if path not in {item["path"] for item in build.files}
            ]
            project = self._projects.get_by_id(build.project_id)
            name = project.name if project else "Proyecto"
            files = [
                *build.files,
                *kept,
                {"path": README, "content": readme(name, _with_kept(plan, brief.previous)), "model": "khaord"},
            ]
            return self._save(build, files=files, status=CodeBuildStatus.COMPLETED, finished_at=_now())
        except Exception as exc:  # noqa: BLE001 - the build must end in a saved state either way
            return self._save(build, status=CodeBuildStatus.FAILED, error_message=str(exc) or type(exc).__name__, finished_at=_now())

    def _brief(self, build: CodeBuild) -> Brief:
        project = self._projects.get_by_id(build.project_id)
        documents = self._documents.list_by_project(build.project_id)
        document = next((d for d in documents if d.id == build.architecture_document_id), None)
        sets = self._sets.list_by_project(build.project_id)
        if project is None or document is None or not sets:
            raise DevelopmentNotReady("The project changed while the build was starting")
        revise = bool(build.plan.get("revise"))
        return Brief(
            project.idea_description,
            sets[0].items,
            document.content,
            build.plan.get("note", ""),
            revise,
            self._previous_files(build) if revise else (),
        )

    def _previous_files(self, build: CodeBuild) -> tuple[tuple[str, str, str], ...]:
        """The newest finished version before this one, without the README the app writes itself."""
        for older in self._builds.list_by_project(build.project_id):
            if older.id == build.id or older.status is not CodeBuildStatus.COMPLETED:
                continue
            return tuple(
                (file["path"], file["content"], file.get("model", "khaord"))
                for file in older.files
                if file.get("path") and file["path"] != README
            )
        return ()

    def _save(self, build: CodeBuild, **changes: Any) -> CodeBuild:
        saved = self._builds.save(replace(build, **changes, updated_at=_now()))
        self._checkpoint()
        return saved

    def _expire_if_stale(self, build: CodeBuild) -> CodeBuild:
        if build.status is CodeBuildStatus.RUNNING and _now() - build.updated_at > STALE_AFTER:
            return self._save(
                build,
                status=CodeBuildStatus.FAILED,
                error_message="The build stopped before finishing (the server may have restarted)",
                finished_at=_now(),
            )
        return build

    def _own_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = self._projects.get_by_id(project_id)
        if project is None or project.user_id != user_id:
            raise ResourceNotFound("Project not found")
        return project


def _with_kept(plan: CodePlan, previous: tuple[tuple[str, str, str], ...]) -> CodePlan:
    """The files the agent rewrote, plus the ones copied from the previous version."""
    planned = {item.path for item in plan.files}
    kept = [PlannedFile(path, "Se conserva de la versión anterior.") for path, _content, _model in previous if path not in planned]
    return CodePlan(plan.summary, [*plan.files, *kept], plan.run_steps)


def _plan_dict(plan: CodePlan, note: str, revise: bool = False) -> dict[str, Any]:
    return {
        "summary": plan.summary,
        "files": [{"path": f.path, "purpose": f.purpose, "depends_on": list(f.depends_on)} for f in plan.files],
        "run_steps": list(plan.run_steps),
        "note": note,
        "revise": revise,
    }
