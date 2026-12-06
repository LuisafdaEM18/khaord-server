from dataclasses import dataclass
from enum import StrEnum


class ModelRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class ModelMessage:
    """One turn sent to the language model. Agents build these; they do not call Ollama."""

    role: ModelRole
    content: str
