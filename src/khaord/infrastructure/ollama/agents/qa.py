from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage, ModelRole
from khaord.application.ports import LanguageModel
from khaord.application.qa import QaReport
from khaord.infrastructure.ollama.agents.base import Agent

_PROMPT = (Path(__file__).resolve().parents[2] / "agents" / "prompts" / "qa.md").read_text(encoding="utf-8")
_ATTEMPTS = 2
#: One review is one request. Keep the code inside Gemini's free call without sending a novel.
FILE_CHARS = 12_000
TOTAL_CHARS = 90_000
#: Groq's free tier takes 8,000 tokens a minute, request and answer together, so its fallback
#: reads a shorter cut of the code. About 3.5 characters a token leaves room for the review.
FALLBACK_FILE_CHARS = 4_000
FALLBACK_TOTAL_CHARS = 14_000

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "verdict", "checks", "findings"],
    "properties": {
        "summary": {"type": "string"},
        "verdict": {"type": "string", "enum": ["aprobar", "devolver"]},
        "checks": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["requirement", "status", "note"],
                "properties": {
                    "requirement": {"type": "string"},
                    "status": {"type": "string", "enum": ["cumple", "parcial", "no cumple"]},
                    "note": {"type": "string"},
                },
            },
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["severity", "title", "where", "detail"],
                "properties": {
                    "severity": {"type": "string", "enum": ["alta", "media", "baja"]},
                    "title": {"type": "string"},
                    "where": {"type": "string"},
                    "detail": {"type": "string"},
                },
            },
        },
    },
}


class _Check(BaseModel):
    requirement: str
    status: str
    note: str


class _Finding(BaseModel):
    severity: str
    title: str
    where: str
    detail: str


class _Review(BaseModel):
    summary: str
    verdict: str
    checks: list[_Check]
    findings: list[_Finding]


def _strip_fences(text: str) -> str:
    lines = text.strip().splitlines()
    if lines and lines[0].lstrip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _requirements_text(items: Sequence[dict[str, Any]]) -> str:
    lines = []
    for item in items:
        if item.get("kind") == "out_of_scope":
            continue
        lines.append(f"- {item.get('code', '')} {item.get('title', '')}: {item.get('description', '')}")
    return "\n".join(lines)


def files_text(files: Sequence[dict[str, str]], file_chars: int, total_chars: int) -> str:
    """The code as the model reads it, within the budget. What did not fit is named, not hidden."""
    chunks, left_out = [], []
    budget = total_chars
    for file in files:
        path = file.get("path", "")
        content = file.get("content", "")
        if not path:
            continue
        if budget <= 0:
            left_out.append(path)
            continue
        piece = content[: min(file_chars, budget)]
        budget -= len(piece)
        note = "\n[cortado]\n" if len(piece) < len(content) else "\n"
        chunks.append(f"--- {path}{note}{piece}")
    text = "\n\n".join(chunks)
    if left_out:
        text += "\n\nArchivos que no entraron en esta revisión: " + ", ".join(left_out)
    return text


@dataclass(frozen=True, slots=True)
class Reader:
    """One model the agent can ask, and how much code fits in its request."""

    name: str
    model: LanguageModel
    file_chars: int = FILE_CHARS
    total_chars: int = TOTAL_CHARS


class QaAgent(Agent):
    """Reads one finished build and returns a review.

    One model call per review. `readers` are tried in order: the main model (Gemini) and then the
    fallback (Groq), which reads a shorter cut of the code. The review records who wrote it.
    """

    name = "qa"

    def __init__(self, readers: Sequence[Reader]) -> None:
        if not readers:
            raise ValueError("The QA agent needs at least one model")
        super().__init__(readers[0].model)
        self._readers = list(readers)

    def review(self, idea: str, requirements: Sequence[dict[str, Any]], files: Sequence[dict[str, str]]) -> QaReport:
        for reader in self._readers:
            content = self._ask(reader, idea, requirements, files)
            if content is not None:
                return QaReport(content=content | {"model": reader.name})
        raise ModelUnavailable("The QA agent did not return a usable review")

    @staticmethod
    def _ask(
        reader: Reader, idea: str, requirements: Sequence[dict[str, Any]], files: Sequence[dict[str, str]]
    ) -> dict[str, Any] | None:
        code = files_text(files, reader.file_chars, reader.total_chars)
        messages = [
            ModelMessage(ModelRole.SYSTEM, _PROMPT),
            ModelMessage(ModelRole.USER, f"Idea:\n{idea}\n\nRequisitos:\n{_requirements_text(requirements)}\n\nCódigo:\n{code}"),
        ]
        for _ in range(_ATTEMPTS):
            try:
                report = _Review.model_validate_json(_strip_fences(reader.model.complete(messages, json_schema=SCHEMA)))
            except ModelUnavailable:
                return None  # out of quota or down: the next model, not the same one again
            except ValidationError:
                continue
            if report.summary.strip():
                return report.model_dump()
        return None
