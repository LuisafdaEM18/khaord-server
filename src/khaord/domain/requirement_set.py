from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class RequirementSetStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SUPERSEDED = "superseded"


@dataclass(slots=True)
class RequirementSet:
    id: UUID
    project_id: UUID
    version: int
    items: list[dict[str, Any]]
    status: RequirementSetStatus
    approved_by_user_id: UUID | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime
