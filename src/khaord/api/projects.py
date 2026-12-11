from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field

from khaord.api.deps import CurrentUser, ProjectServiceDep
from khaord.application.exceptions import InvalidProjectData, ProjectLocked, ResourceNotFound
from khaord.domain.project import Project

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    idea_description: str = Field(min_length=1)


class ProjectUpdateRequest(BaseModel):
    """Only the fields that are sent change."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    idea_description: str | None = Field(default=None, min_length=1)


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


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: UUID, current_user: CurrentUser, projects: ProjectServiceDep) -> Project:
    try:
        return projects.get_project(current_user.id, project_id)
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: UUID,
    body: ProjectUpdateRequest,
    current_user: CurrentUser,
    projects: ProjectServiceDep,
) -> Project:
    try:
        return projects.update_project(
            current_user.id,
            project_id,
            name=body.name,
            idea_description=body.idea_description,
        )
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectLocked as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidProjectData as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: UUID, current_user: CurrentUser, projects: ProjectServiceDep) -> Response:
    try:
        projects.delete_project(current_user.id, project_id)
    except ResourceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
