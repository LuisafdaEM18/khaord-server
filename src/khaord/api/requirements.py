from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from khaord.api.deps import CurrentUser, RequirementsServiceDep
from khaord.application.exceptions import (
    InvalidRequirementsInput,
    InvalidRequirementsState,
    ModelUnavailable,
    ResourceNotFound,
)
from khaord.application.requirements import RequirementsState

router = APIRouter(tags=["requirements"])


class RunResponse(BaseModel):
    id: UUID
    status: str
    current_step: str | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None


class RequirementSetResponse(BaseModel):
    id: UUID
    version: int
    status: str
    items: list[dict[str, Any]]
    approved_at: datetime | None
    updated_at: datetime


class RequirementsStateResponse(BaseModel):
    """`questions` is set while the agent waits for answers; `requirement_set` once it has drafted them."""

    run: RunResponse | None
    questions: list[str] | None
    requirement_set: RequirementSetResponse | None


class AnswersRequest(BaseModel):
    answers: list[str] = Field(min_length=1, max_length=10)


class EditRequest(BaseModel):
    items: list[dict[str, Any]] = Field(min_length=1, max_length=50)


class RejectRequest(BaseModel):
    feedback: str = Field(min_length=1, max_length=2000)


def _response(state: RequirementsState) -> RequirementsStateResponse:
    run, current = state.run, state.requirement_set
    return RequirementsStateResponse(
        run=RunResponse(
            id=run.id,
            status=run.status.value,
            current_step=run.current_step,
            error_message=run.error_message,
            started_at=run.started_at,
            finished_at=run.finished_at,
        )
        if run
        else None,
        questions=state.questions,
        requirement_set=RequirementSetResponse(
            id=current.id,
            version=current.version,
            status=current.status.value,
            items=current.items,
            approved_at=current.approved_at,
            updated_at=current.updated_at,
        )
        if current
        else None,
    )


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ResourceNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, InvalidRequirementsState):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, InvalidRequirementsInput):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    if isinstance(exc, ModelUnavailable):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    raise exc


_HANDLED = (ResourceNotFound, InvalidRequirementsState, InvalidRequirementsInput, ModelUnavailable)


@router.get("/projects/{project_id}/requirements", response_model=RequirementsStateResponse)
def get_requirements(project_id: UUID, user: CurrentUser, service: RequirementsServiceDep):
    try:
        return _response(service.get_state(user.id, project_id))
    except _HANDLED as exc:
        raise _http_error(exc) from exc


@router.post(
    "/projects/{project_id}/requirements",
    response_model=RequirementsStateResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_requirements(project_id: UUID, user: CurrentUser, service: RequirementsServiceDep):
    """Run the requirements agent on the project's idea. It answers with questions or a draft."""
    try:
        return _response(service.start(user.id, project_id))
    except _HANDLED as exc:
        raise _http_error(exc) from exc


@router.post("/runs/{run_id}/answers", response_model=RequirementsStateResponse)
def answer_questions(run_id: UUID, body: AnswersRequest, user: CurrentUser, service: RequirementsServiceDep):
    try:
        return _response(service.answer(user.id, run_id, body.answers))
    except _HANDLED as exc:
        raise _http_error(exc) from exc


@router.post("/requirement-sets/{requirement_set_id}/approve", response_model=RequirementsStateResponse)
def approve_requirements(requirement_set_id: UUID, user: CurrentUser, service: RequirementsServiceDep):
    try:
        return _response(service.approve(user.id, requirement_set_id))
    except _HANDLED as exc:
        raise _http_error(exc) from exc


@router.patch("/requirement-sets/{requirement_set_id}", response_model=RequirementsStateResponse)
def edit_requirements(
    requirement_set_id: UUID,
    body: EditRequest,
    user: CurrentUser,
    service: RequirementsServiceDep,
):
    try:
        return _response(service.edit(user.id, requirement_set_id, body.items))
    except _HANDLED as exc:
        raise _http_error(exc) from exc


@router.post("/requirement-sets/{requirement_set_id}/reject", response_model=RequirementsStateResponse)
def reject_requirements(
    requirement_set_id: UUID,
    body: RejectRequest,
    user: CurrentUser,
    service: RequirementsServiceDep,
):
    """Discard this version and draft a new one with the user's feedback."""
    try:
        return _response(service.reject(user.id, requirement_set_id, body.feedback))
    except _HANDLED as exc:
        raise _http_error(exc) from exc
