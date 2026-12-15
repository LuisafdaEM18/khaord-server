import json
import re
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from khaord.application.development import Brief, CodePlan, PlannedFile, README, WrittenFile
from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage, ModelRole
from khaord.application.ports import LanguageModel
from khaord.infrastructure.ollama.agents.base import Agent

_PROMPTS = Path(__file__).resolve().parents[2] / "agents" / "prompts"
_PLAN_PROMPT = (_PROMPTS / "development_plan.md").read_text(encoding="utf-8")
_FILE_PROMPT = (_PROMPTS / "development_file.md").read_text(encoding="utf-8")

_ATTEMPTS = 2
MAX_FILES = 16
MAX_FILE_CHARS = 60_000
#: Context sent with each file. Small enough for Groq's free 8,000 tokens a minute when it takes over.
_ARCHITECTURE_CHARS = 8_000
_DEPENDENCY_CHARS = 6_000
#: When every model fails (e.g. both quotas are spent for the minute), wait and try again.
ROUNDS = 3
WAIT_SECONDS = 30.0

_SAFE_PATH = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*(/[A-Za-z0-9_][A-Za-z0-9_.\-]*)*$")

#: Strict JSON schema for the plan; the provider rejects any answer that does not match it.
PLAN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "files", "run_steps"],
    "properties": {
        "summary": {"type": "string"},
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["path", "purpose", "depends_on"],
                "properties": {
                    "path": {"type": "string"},
                    "purpose": {"type": "string"},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "run_steps": {"type": "array", "items": {"type": "string"}},
    },
}


class _File(BaseModel):
    path: str
    purpose: str
    depends_on: list[str]


class _Plan(BaseModel):
    summary: str
    files: list[_File]
    run_steps: list[str]


def safe_path(path: str) -> str | None:
    """A relative path with plain names only, or None: it ends up inside a zip on someone's disk."""
    clean = path.strip().strip("/").replace("\\", "/")
    if len(clean) > 120 or not _SAFE_PATH.match(clean) or any(part in (".", "..") for part in clean.split("/")):
        return None
    return clean


def strip_fences(text: str) -> str:
    """Remove a ``` block around the whole answer, which some models add although asked not to."""
    lines = text.strip().splitlines()
    if lines and lines[0].lstrip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip() + "\n"


def _requirements_text(items: Sequence[dict[str, Any]]) -> str:
    lines = []
    for item in items:
        if item.get("kind") == "out_of_scope":
            lines.append(f"- Fuera de alcance: {item.get('title', '')}")
        else:
            lines.append(f"- {item.get('code', '')} {item.get('title', '')}: {item.get('description', '')}")
    return "\n".join(lines)


def _brief_text(brief: Brief) -> str:
    architecture = json.dumps(brief.architecture, ensure_ascii=False)[:_ARCHITECTURE_CHARS]
    text = (
        f"Idea del proyecto:\n{brief.idea}\n\nRequisitos aprobados:\n{_requirements_text(brief.requirements)}"
        f"\n\nPlano de arquitectura (JSON):\n{architecture}"
    )
    if brief.note:
        text += f"\n\nCambio que pide la persona:\n{brief.note}"
    return text


class DevelopmentAgent(Agent):
    """Plans a small app from the architecture and writes it file by file.

    `models` are tried in order on every call: the first is the main model (Gemini) and the rest
    are fallbacks (Groq), so a spent quota does not stop the build. Each file records who wrote it.
    """

    name = "development"

    def __init__(
        self,
        models: Sequence[tuple[str, LanguageModel]],
        *,
        sleep: Callable[[float], None] = time.sleep,
        rounds: int = ROUNDS,
        wait_seconds: float = WAIT_SECONDS,
    ) -> None:
        if not models:
            raise ValueError("The development agent needs at least one model")
        super().__init__(models[0][1])
        self._models = list(models)
        self._sleep = sleep
        self._rounds = rounds
        self._wait_seconds = wait_seconds

    def plan(self, brief: Brief) -> CodePlan:
        messages = [ModelMessage(ModelRole.SYSTEM, _PLAN_PROMPT), ModelMessage(ModelRole.USER, _brief_text(brief))]
        for _ in range(_ATTEMPTS):
            raw, _model = self._ask(messages, PLAN_SCHEMA)
            try:
                plan = self._to_plan(_Plan.model_validate_json(raw))
            except ValidationError:
                continue
            if plan is not None:
                return plan
        raise ModelUnavailable("The development agent did not return a usable plan")

    def write(self, brief: Brief, plan: CodePlan, file: PlannedFile, written: dict[str, str]) -> WrittenFile:
        listing = "\n".join(f"- {f.path}: {f.purpose}" for f in plan.files)
        context, budget = [], _DEPENDENCY_CHARS
        for path in file.depends_on:
            content = written.get(path)
            if content and budget > 0:
                context.append(f"--- {path}\n{content[:budget]}")
                budget -= len(content)
        messages = [
            ModelMessage(ModelRole.SYSTEM, _FILE_PROMPT),
            ModelMessage(
                ModelRole.USER,
                f"{_brief_text(brief)}\n\nArchivos del proyecto:\n{listing}"
                + (f"\n\nArchivos de los que depende:\n" + "\n\n".join(context) if context else "")
                + f"\n\nEscribe ahora `{file.path}`: {file.purpose}",
            ),
        ]
        for _ in range(_ATTEMPTS):
            raw, model = self._ask(messages, None)
            content = strip_fences(raw)
            if content.strip():
                return WrittenFile(content=content[:MAX_FILE_CHARS], model=model)
        raise ModelUnavailable(f"The development agent could not write {file.path}")

    def _ask(self, messages: Sequence[ModelMessage], schema: Mapping[str, Any] | None) -> tuple[str, str]:
        last: ModelUnavailable | None = None
        for round_number in range(self._rounds):
            for name, model in self._models:
                try:
                    return model.complete(messages, json_schema=schema), name
                except ModelUnavailable as exc:
                    last = exc
            if round_number < self._rounds - 1:
                self._sleep(self._wait_seconds)
        raise ModelUnavailable(f"No development model answered: {last}")

    @staticmethod
    def _to_plan(output: _Plan) -> CodePlan | None:
        files: list[PlannedFile] = []
        for item in output.files:
            path = safe_path(item.path)
            if path is None or path.lower() == README.lower() or any(f.path == path for f in files):
                continue
            earlier = {f.path for f in files}
            depends = [p for p in (safe_path(d) for d in item.depends_on) if p in earlier]
            files.append(PlannedFile(path=path, purpose=item.purpose.strip(), depends_on=depends))
        files = files[:MAX_FILES]
        if len(files) < 2 or not output.summary.strip():
            return None
        steps = [s.strip() for s in output.run_steps if s.strip()]
        return CodePlan(summary=output.summary.strip(), files=files, run_steps=steps)
