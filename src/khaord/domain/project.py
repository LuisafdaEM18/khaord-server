from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    REQUIREMENTS_REVIEW = "requirements_review"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(slots=True)
class Project:
    id: UUID
    user_id: UUID
    name: str
    idea_description: str
    status: ProjectStatus
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime
