from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class ArchitectureDocument:
    """The technical shape the architecture agent proposed for one project.

    `content` holds the summary, stack, screens, entities, endpoints and decisions.
    `research_report_id` is the report this version was designed from.
    """

    id: UUID
    project_id: UUID
    research_report_id: UUID | None
    version: int
    content: dict[str, Any]
    created_at: datetime
    #: When the person confirmed it; code is written only from an approved architecture.
    approved_at: datetime | None = None
