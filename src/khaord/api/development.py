import io
import zipfile
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from pydantic import BaseModel, Field

from khaord.api.deps import BuildRunnerDep, CurrentUser, DevelopmentServiceDep
from khaord.application.exceptions import DevelopmentInProgress, DevelopmentNotReady, ResourceNotFound
from khaord.domain.code_build import CodeBuild, CodeBuildStatus

router = APIRouter(tags=["development"])


class CodeFileResponse(BaseModel):
    path: str
    content: str
    model: str


class CodeBuildResponse(BaseModel):
    """`plan` has summary, files (path, purpose, depends_on) and run_steps once the agent planned.

    While `status` is `running`, `files` grows; progress is `len(files)` of `len(plan.files)`.
    """

    id: UUID
    version: int
    architecture_document_id: UUID | None
    status: str
    plan: dict[str, Any]
    files: list[CodeFileResponse]
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None
    #: Null until the person confirms the finished code.
    approved_at: datetime | None


class DevelopmentStateResponse(BaseModel):
    """`build` is null until the agent has started writing code for the project."""

    build: CodeBuildResponse | None


class AgentNote(BaseModel):
    """What the person wants changed on a new version. Empty on the first run."""

    note: str = Field(default="", max_length=8000)
    #: True when the note is a QA correction: rewrite only those files and keep the rest.
    revise: bool = False


def _response(build: CodeBuild | None) -> DevelopmentStateResponse:
    if build is None:
        return DevelopmentStateResponse(build=None)
    return DevelopmentStateResponse(
        build=CodeBuildResponse(
            id=build.id,
            version=build.version,
            architecture_document_id=build.architecture_document_id,
            status=build.status.value,
            plan=build.plan,
            files=[CodeFileResponse(**f) for f in build.files],
            error_message=build.error_message,
            created_at=build.created_at,
            updated_at=build.updated_at,
            finished_at=build.finished_at,
            approved_at=build.approved_at,
        )
    )


@router.get("/projects/{project_id}/development", response_model=DevelopmentStateResponse)
def get_development(project_id: UUID, user: CurrentUser, service: DevelopmentServiceDep):
    """The latest build. Poll it every few seconds while `status` is `running`."""
    try:
        return _response(service.get_build(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/development",
    response_model=DevelopmentStateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_development(
    project_id: UUID,
    user: CurrentUser,
    service: DevelopmentServiceDep,
    run: BuildRunnerDep,
    background: BackgroundTasks,
    body: AgentNote | None = None,
):
    """Start writing a new version of the code. Answers at once; the files are written afterwards."""
    try:
        build = service.start(user.id, project_id, body.note if body else "", revise=bool(body and body.revise))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (DevelopmentNotReady, DevelopmentInProgress) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    background.add_task(run, build.id)
    return _response(build)


@router.post("/projects/{project_id}/development/approve", response_model=DevelopmentStateResponse)
def approve_development(project_id: UUID, user: CurrentUser, service: DevelopmentServiceDep):
    """Confirm the latest finished build. `409` while it is still being written or if it failed."""
    try:
        return _response(service.approve(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DevelopmentNotReady as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/projects/{project_id}/development/download")
def download_development(project_id: UUID, user: CurrentUser, service: DevelopmentServiceDep) -> Response:
    """The latest finished build as a .zip with every file and the README."""
    try:
        build = service.get_build(user.id, project_id)
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if build is None or build.status is not CodeBuildStatus.COMPLETED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="There is no finished build to download")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in build.files:
            archive.writestr(file["path"], file["content"])
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="khaord-v{build.version}.zip"'},
    )
