from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from khaord.api.deps import CurrentUser, QaServiceDep
from khaord.application.exceptions import ModelUnavailable, QaNotReady, ResourceNotFound
from khaord.domain.qa_review import QaReview

router = APIRouter(tags=["qa"])


class QaReviewResponse(BaseModel):
    """`content` has summary, verdict, checks and findings."""

    id: UUID
    version: int
    code_build_id: UUID | None
    content: dict[str, Any]
    created_at: datetime


class QaStateResponse(BaseModel):
    """`review` is null until the agent has read a finished build."""

    review: QaReviewResponse | None


def _response(review: QaReview | None) -> QaStateResponse:
    if review is None:
        return QaStateResponse(review=None)
    return QaStateResponse(
        review=QaReviewResponse(
            id=review.id,
            version=review.version,
            code_build_id=review.code_build_id,
            content=review.content,
            created_at=review.created_at,
        )
    )


@router.get("/projects/{project_id}/qa", response_model=QaStateResponse)
def get_qa(project_id: UUID, user: CurrentUser, service: QaServiceDep):
    try:
        return _response(service.get_review(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/projects/{project_id}/qa", response_model=QaStateResponse, status_code=status.HTTP_201_CREATED)
def start_qa(project_id: UUID, user: CurrentUser, service: QaServiceDep):
    """Read the latest finished build and save a new review. One model call; it can take a minute."""
    try:
        return _response(service.review(user.id, project_id))
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except QaNotReady as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
