from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class QaReview:
    """What the QA agent found in one version of the generated code.

    `content` has summary, verdict (`aprobar` or `devolver`), checks and findings.
    `code_build_id` is the build this review read.
    """

    id: UUID
    project_id: UUID
    code_build_id: UUID | None
    version: int
    content: dict[str, Any]
    created_at: datetime
