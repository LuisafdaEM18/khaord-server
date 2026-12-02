from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from khaord.api.deps import CurrentUser, ProjectServiceDep
from khaord.application.exceptions import InvalidProjectData
from khaord.domain.project import Project

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    idea_description: str = Field(min_length=1)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    idea_description: str
    status: str
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreateRequest,
    current_user: CurrentUser,
    projects: ProjectServiceDep,
) -> Project:
    try:
        return projects.create_project(current_user.id, body.name, body.idea_description)
    except InvalidProjectData as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[ProjectResponse])
def list_projects(current_user: CurrentUser, projects: ProjectServiceDep) -> list[Project]:
    return projects.list_projects(current_user.id)
