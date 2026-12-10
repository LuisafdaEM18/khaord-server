import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage, ModelRole
from khaord.application.requirements import Analysis, DraftRequirement, QuestionRound
from khaord.infrastructure.ollama.agents.base import Agent

_PROMPT = (Path(__file__).resolve().parents[2] / "agents" / "prompts" / "requirements.md").read_text(
    encoding="utf-8"
)
_MAX_QUESTIONS = 3
_ATTEMPTS = 2

#: Strict JSON schema sent to the model; the provider rejects any answer that does not match it.
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["questions", "requirements", "out_of_scope"],
    "properties": {
        "questions": {"type": "array", "items": {"type": "string"}},
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "description", "priority", "acceptance_criteria"],
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "priority": {"type": "string", "enum": ["alta", "media", "baja"]},
                    "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "out_of_scope": {"type": "array", "items": {"type": "string"}},
    },
}


class _Requirement(BaseModel):
    title: str
    description: str
    priority: Literal["alta", "media", "baja"]
    acceptance_criteria: list[str]


class _Output(BaseModel):
    questions: list[str]
    requirements: list[_Requirement]
    out_of_scope: list[str]


def _texts(values: Sequence[str]) -> list[str]:
    return [v.strip() for v in values if v and v.strip()]


class RequirementsAgent(Agent):
    """Reads the idea, asks what is missing, and drafts requirements as structured JSON."""

    name = "requirements"

    def analyze(
        self,
        idea: str,
        rounds: Sequence[QuestionRound],
        *,
        must_conclude: bool,
        feedback: str | None = None,
    ) -> Analysis:
        messages = self._messages(idea, rounds, must_conclude=must_conclude, feedback=feedback)
        for _ in range(_ATTEMPTS):
            raw = self.complete(messages, json_schema=SCHEMA)
            try:
                output = _Output.model_validate_json(raw)
            except ValidationError:
                continue
            analysis = self._to_analysis(output, must_conclude=must_conclude)
            if analysis is not None:
                return analysis
        raise ModelUnavailable("The requirements agent did not return a usable answer")

    @staticmethod
    def _messages(
        idea: str,
        rounds: Sequence[QuestionRound],
        *,
        must_conclude: bool,
        feedback: str | None,
    ) -> list[ModelMessage]:
        messages = [
            ModelMessage(ModelRole.SYSTEM, _PROMPT),
            ModelMessage(ModelRole.USER, f"Idea del proyecto:\n{idea}"),
        ]
        for r in rounds:
            asked = {"questions": r.questions, "requirements": [], "out_of_scope": []}
            messages.append(ModelMessage(ModelRole.ASSISTANT, json.dumps(asked, ensure_ascii=False)))
            answers = "\n".join(
                f"{i}. {question}\n   Respuesta: {reply}"
                for i, (question, reply) in enumerate(zip(r.questions, r.answers), start=1)
            )
            messages.append(ModelMessage(ModelRole.USER, f"Mis respuestas:\n{answers}"))
        if feedback:
            messages.append(
                ModelMessage(
                    ModelRole.USER,
                    "Rechacé la versión anterior de los requisitos. Redáctalos de nuevo teniendo en cuenta "
                    f"este comentario:\n{feedback}",
                )
            )
        if must_conclude:
            messages.append(
                ModelMessage(
                    ModelRole.USER,
                    "Ya no hagas más preguntas. Redacta los requisitos con la información disponible; "
                    "si algo sigue sin definirse, elige la opción más simple y razonable.",
                )
            )
        return messages

    @staticmethod
    def _to_analysis(output: _Output, *, must_conclude: bool) -> Analysis | None:
        requirements = [
            DraftRequirement(
                title=r.title.strip(),
                description=r.description.strip(),
                priority=r.priority,
                acceptance_criteria=_texts(r.acceptance_criteria),
            )
            for r in output.requirements
            if r.title.strip()
        ]
        questions = [] if must_conclude else _texts(output.questions)[:_MAX_QUESTIONS]
        if requirements:
            return Analysis(requirements=requirements, out_of_scope=_texts(output.out_of_scope))
        if questions:
            return Analysis(questions=questions)
        return None
