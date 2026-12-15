import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from khaord.application.architecture import ArchitecturePlan
from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage, ModelRole
from khaord.application.ports import LanguageModel
from khaord.infrastructure.ollama.agents.base import Agent

_PROMPT = (Path(__file__).resolve().parents[2] / "agents" / "prompts" / "architecture.md").read_text(
    encoding="utf-8"
)
_ATTEMPTS = 2

ROLES = ("frontend", "backend", "base de datos", "autenticación", "pagos", "hosting", "otro")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")

#: JSON shape the model must fill. DeepSeek receives it as json_object, so the prompt states the same fields.
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "stack", "screens", "database", "entities", "endpoints", "decisions"],
    "properties": {
        "summary": {"type": "string"},
        "stack": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "role", "reason"],
                "properties": {
                    "name": {"type": "string"},
                    "role": {"type": "string", "enum": list(ROLES)},
                    "reason": {"type": "string"},
                },
            },
        },
        "screens": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "purpose", "covers"],
                "properties": {
                    "name": {"type": "string"},
                    "purpose": {"type": "string"},
                    "covers": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "database": {
            "type": "object",
            "additionalProperties": False,
            "required": ["kind", "engine", "reason"],
            "properties": {
                "kind": {"type": "string", "enum": ["relacional", "no relacional"]},
                "engine": {"type": "string"},
                "reason": {"type": "string"},
            },
        },
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "purpose", "fields", "relations"],
                "properties": {
                    "name": {"type": "string"},
                    "purpose": {"type": "string"},
                    "fields": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["name", "type", "notes"],
                            "properties": {
                                "name": {"type": "string"},
                                "type": {"type": "string"},
                                "notes": {"type": "string"},
                            },
                        },
                    },
                    "relations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["to", "label"],
                            "properties": {
                                "to": {"type": "string"},
                                "label": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
        "endpoints": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["method", "path", "purpose", "auth"],
                "properties": {
                    "method": {"type": "string", "enum": list(METHODS)},
                    "path": {"type": "string"},
                    "purpose": {"type": "string"},
                    "auth": {"type": "boolean"},
                },
            },
        },
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "choice", "reason"],
                "properties": {
                    "title": {"type": "string"},
                    "choice": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
}


class _Piece(BaseModel):
    name: str
    role: Literal["frontend", "backend", "base de datos", "autenticación", "pagos", "hosting", "otro"]
    reason: str


class _Screen(BaseModel):
    name: str
    purpose: str
    covers: list[str]


class _Field(BaseModel):
    name: str
    type: str
    notes: str


class _Relation(BaseModel):
    to: str
    label: str


class _Database(BaseModel):
    kind: Literal["relacional", "no relacional"]
    engine: str
    reason: str


class _Entity(BaseModel):
    name: str
    purpose: str
    fields: list[_Field]
    relations: list[_Relation]


class _Endpoint(BaseModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str
    purpose: str
    auth: bool


class _Decision(BaseModel):
    title: str
    choice: str
    reason: str


class _Output(BaseModel):
    summary: str
    stack: list[_Piece]
    screens: list[_Screen]
    database: _Database
    entities: list[_Entity]
    endpoints: list[_Endpoint]
    decisions: list[_Decision]


def _requirements_text(items: Sequence[dict[str, Any]]) -> str:
    lines = []
    for item in items:
        if item.get("kind") == "out_of_scope":
            lines.append(f"- Fuera de alcance: {item.get('title', '')}")
        else:
            lines.append(
                f"- {item.get('code', '')} {item.get('title', '')} ({item.get('priority', '')}): {item.get('description', '')}"
            )
    return "\n".join(lines)


def _json_text(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[: text.rfind("```")].strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


class ArchitectureAgent(Agent):
    """Turns approved requirements and the research report into a plan another agent can program."""

    name = "architecture"

    def __init__(self, model: LanguageModel) -> None:
        super().__init__(model)

    def design(
        self,
        idea: str,
        requirements: Sequence[dict[str, Any]],
        research: dict[str, Any],
        note: str = "",
    ) -> ArchitecturePlan:
        report = json.dumps(research, ensure_ascii=False)
        change = note.strip()
        asked = (
            f"\n\nLa persona ya vio un plano y pide este cambio:\n{change}\nAplícalo. No repitas lo que pidió corregir."
            if change
            else ""
        )
        messages = [
            ModelMessage(ModelRole.SYSTEM, _PROMPT),
            ModelMessage(
                ModelRole.USER,
                f"Idea del proyecto:\n{idea}\n\nRequisitos aprobados:\n{_requirements_text(requirements)}\n\n"
                f"Informe de investigación (JSON):\n{report}{asked}\n\nResponde solo con el JSON del plano.",
            ),
        ]
        for _ in range(_ATTEMPTS):
            raw = self.complete(messages, json_schema=SCHEMA)
            try:
                output = _Output.model_validate_json(_json_text(raw))
            except ValidationError:
                continue
            plan = self._plan(output)
            if plan is not None:
                return plan
        raise ModelUnavailable("The architecture agent did not return a usable answer")

    @staticmethod
    def _plan(output: _Output) -> ArchitecturePlan | None:
        stack = [
            {"name": piece.name.strip(), "role": piece.role, "reason": piece.reason.strip()}
            for piece in output.stack
            if piece.name.strip()
        ][:8]
        screens = [
            {
                "name": screen.name.strip(),
                "purpose": screen.purpose.strip(),
                "covers": [code.strip() for code in screen.covers if code.strip()],
            }
            for screen in output.screens
            if screen.name.strip()
        ][:12]
        entities = []
        for entity in output.entities:
            if not entity.name.strip():
                continue
            fields = [
                {"name": field.name.strip(), "type": field.type.strip(), "notes": field.notes.strip()}
                for field in entity.fields
                if field.name.strip()
            ]
            relations = [
                {"to": link.to.strip(), "label": link.label.strip()}
                for link in entity.relations
                if link.to.strip() or link.label.strip()
            ]
            entities.append(
                {
                    "name": entity.name.strip(),
                    "purpose": entity.purpose.strip(),
                    "fields": fields,
                    "relations": relations,
                }
            )
        entities = entities[:10]
        endpoints = [
            {
                "method": endpoint.method,
                "path": endpoint.path.strip(),
                "purpose": endpoint.purpose.strip(),
                "auth": endpoint.auth,
            }
            for endpoint in output.endpoints
            if endpoint.path.strip().startswith("/")
        ][:16]
        decisions = [
            {"title": item.title.strip(), "choice": item.choice.strip(), "reason": item.reason.strip()}
            for item in output.decisions
            if item.title.strip()
        ][:6]
        summary = output.summary.strip()
        if not summary or not stack or not screens:
            return None
        return ArchitecturePlan(
            content={
                "summary": summary,
                "stack": stack,
                "screens": screens,
                "database": {
                    "kind": output.database.kind,
                    "engine": output.database.engine.strip(),
                    "reason": output.database.reason.strip(),
                },
                "entities": entities,
                "endpoints": endpoints,
                "decisions": decisions,
            }
        )
