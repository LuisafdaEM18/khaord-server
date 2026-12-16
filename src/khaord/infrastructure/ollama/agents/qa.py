from collections.abc import Sequence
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
_FILE_CHARS = 12_000
_TOTAL_CHARS = 90_000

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


def _files_text(files: Sequence[dict[str, str]]) -> str:
    chunks = []
    budget = _TOTAL_CHARS
    for file in files:
        path = file.get("path", "")
        content = file.get("content", "")
        if not path or budget <= 0:
            continue
        piece = content[: min(_FILE_CHARS, budget)]
        budget -= len(piece)
        note = "\n[cortado]\n" if len(piece) < len(content) else "\n"
        chunks.append(f"--- {path}{note}{piece}")
    return "\n\n".join(chunks)


class QaAgent(Agent):
    """Reads one finished build and returns a review. A single model call, on purpose."""

    name = "qa"

    def __init__(self, model: LanguageModel) -> None:
        super().__init__(model)

    def review(self, idea: str, requirements: Sequence[dict[str, Any]], files: Sequence[dict[str, str]]) -> QaReport:
        messages = [
            ModelMessage(ModelRole.SYSTEM, _PROMPT),
            ModelMessage(
                ModelRole.USER,
                f"Idea:\n{idea}\n\nRequisitos:\n{_requirements_text(requirements)}\n\nCódigo:\n{_files_text(files)}",
            ),
        ]
        for _ in range(_ATTEMPTS):
            try:
                raw = self.complete(messages, SCHEMA)
                report = _Review.model_validate_json(_strip_fences(raw))
            except (ModelUnavailable, ValidationError):
                continue
            if report.summary.strip():
                return QaReport(content=report.model_dump())
        raise ModelUnavailable("The QA agent did not return a usable review")
