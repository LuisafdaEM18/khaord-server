from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class ResearchReport:
    """What the research agent found for a project's approved requirements.

    `content` holds the summary, similar products, suggested technologies and risks.
    `sources` are the pages the agent actually visited ({"title", "url"}); empty when it could not
    search the web, which `searched_web` records.
    """

    id: UUID
    project_id: UUID
    requirement_set_id: UUID | None
    version: int
    content: dict[str, Any]
    sources: list[dict[str, str]]
    searched_web: bool
    created_at: datetime
    #: When the person confirmed it; the architecture is designed only from an approved report.
    approved_at: datetime | None = None
