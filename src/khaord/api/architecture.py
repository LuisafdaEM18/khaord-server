from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from khaord.api.deps import ArchitectureServiceDep, CurrentUser
from khaord.application.exceptions import ArchitectureNotReady, ModelUnavailable, ResourceNotFound
from khaord.domain.architecture import ArchitectureDocument

router = APIRouter(tags=["architecture"])


class ArchitectureDocumentResponse(BaseModel):
    """`content` has: summary, stack, screens, entities, endpoints, decisions."""

    id: UUID
    version: int
    research_report_id: UUID | None
    content: dict[str, Any]
    created_at: datetime
    #: Null until the person confirms the plan; the development agent needs it.
    approved_at: datetime | None


class ArchitectureStateResponse(BaseModel):
    """`document` is null until the agent has designed the project."""

    document: ArchitectureDocumentResponse | None


def _response(document: ArchitectureDocument | None) -> ArchitectureStateResponse:
    if document is None:
        return ArchitectureStateResponse(document=None)
    return ArchitectureStateResponse(
        document=ArchitectureDocumentResponse(
            id=document.id,
            version=document.version,
            research_report_id=document.research_report_id,
            content=document.content,
            created_at=document.created_at,
            approved_at=document.approved_at,
        )
    )


@router.get("/projects/{project_id}/architecture", response_model=ArchitectureStateResponse)
def get_architecture(project_id: UUID, user: CurrentUser, service: ArchitectureServiceDep):
    try:
        return _response(service.get_document(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


class AgentNote(BaseModel):
    """What the person wants changed on a new version. Empty on the first run."""

    note: str = ""


@router.post(
    "/projects/{project_id}/architecture",
    response_model=ArchitectureStateResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_architecture(project_id: UUID, user: CurrentUser, service: ArchitectureServiceDep, body: AgentNote | None = None):
    """Design a new version of the architecture from the latest research report."""
    try:
        note = body.note if body else ""
        return _response(service.design(user.id, project_id, note))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ArchitectureNotReady as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/projects/{project_id}/architecture/approve", response_model=ArchitectureStateResponse)
def approve_architecture(project_id: UUID, user: CurrentUser, service: ArchitectureServiceDep):
    """Confirm the latest architecture. Code is written only from an approved one."""
    try:
        return _response(service.approve(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ArchitectureNotReady as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
