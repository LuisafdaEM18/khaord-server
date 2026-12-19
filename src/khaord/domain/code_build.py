from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class CodeBuildStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(slots=True)
class CodeBuild:
    """The code the development agent wrote for one architecture version.

    It runs in the background, so it is saved while it works: `plan` holds the summary, the planned
    files and the steps to run the app; `files` grows one entry ({"path", "content", "model"}) per
    file written. `model` records which model wrote it, since a fallback may take over.
    """

    id: UUID
    project_id: UUID
    architecture_document_id: UUID | None
    version: int
    status: CodeBuildStatus
    plan: dict[str, Any]
    files: list[dict[str, str]]
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None
    #: When the person confirmed the finished code.
    approved_at: datetime | None = None
