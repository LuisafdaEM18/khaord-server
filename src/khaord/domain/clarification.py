from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(slots=True)
class Clarification:
    """One round of questions an agent asked during a run, and the user's answers once given."""

    id: UUID
    run_id: UUID
    round: int
    questions: list[str]
    answers: list[str] | None
    created_at: datetime
    answered_at: datetime | None
