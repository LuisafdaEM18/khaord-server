from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from khaord.api.deps import CurrentUser, ResearchServiceDep
from khaord.application.exceptions import ModelUnavailable, ResearchNotReady, ResourceNotFound
from khaord.domain.research_report import ResearchReport

router = APIRouter(tags=["research"])


class SourceResponse(BaseModel):
    title: str
    url: str


class ResearchReportResponse(BaseModel):
    """`content` has: summary, similar_products, technologies, risks."""

    id: UUID
    version: int
    requirement_set_id: UUID | None
    content: dict[str, Any]
    sources: list[SourceResponse]
    searched_web: bool
    created_at: datetime
    #: Null until the person confirms the report; the architecture needs it.
    approved_at: datetime | None


class ResearchStateResponse(BaseModel):
    """`report` is null until the agent has researched the project."""

    report: ResearchReportResponse | None


def _response(report: ResearchReport | None) -> ResearchStateResponse:
    if report is None:
        return ResearchStateResponse(report=None)
    return ResearchStateResponse(
        report=ResearchReportResponse(
            id=report.id,
            version=report.version,
            requirement_set_id=report.requirement_set_id,
            content=report.content,
            sources=[SourceResponse(**source) for source in report.sources],
            searched_web=report.searched_web,
            created_at=report.created_at,
            approved_at=report.approved_at,
        )
    )


@router.get("/projects/{project_id}/research", response_model=ResearchStateResponse)
def get_research(project_id: UUID, user: CurrentUser, service: ResearchServiceDep):
    try:
        return _response(service.get_report(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


class AgentNote(BaseModel):
    """What the person wants changed on a new version. Empty on the first run."""

    note: str = ""


@router.post(
    "/projects/{project_id}/research",
    response_model=ResearchStateResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_research(project_id: UUID, user: CurrentUser, service: ResearchServiceDep, body: AgentNote | None = None):
    """Search the web and save a new version of the report. Takes from a few seconds to a minute."""
    try:
        note = body.note if body else ""
        return _response(service.research(user.id, project_id, note))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResearchNotReady as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/projects/{project_id}/research/approve", response_model=ResearchStateResponse)
def approve_research(project_id: UUID, user: CurrentUser, service: ResearchServiceDep):
    """Confirm the latest report. The architecture is designed only from an approved one."""
    try:
        return _response(service.approve(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResearchNotReady as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
