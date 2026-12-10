import json

import pytest

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelRole
from khaord.application.requirements import QuestionRound
from khaord.infrastructure.ollama.agents.requirements import SCHEMA, RequirementsAgent


class FakeModel:
    def __init__(self, *replies: str) -> None:
        self._replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, messages, json_schema=None) -> str:
        self.calls.append({"messages": list(messages), "json_schema": json_schema})
        return self._replies.pop(0)

    def available(self) -> bool:
        return True


def reply(questions=(), requirements=(), out_of_scope=()) -> str:
    return json.dumps({"questions": list(questions), "requirements": list(requirements), "out_of_scope": list(out_of_scope)})


REQ = {"title": " Reserva ", "description": "El sistema debe…", "priority": "alta", "acceptance_criteria": ["uno", " "]}


def test_questions_are_returned_and_the_schema_is_sent() -> None:
    model = FakeModel(reply(questions=["¿Quién?", "¿Cuándo?", "¿Cómo?", "¿Cuánto?"]))

    analysis = RequirementsAgent(model).analyze("Idea", [], must_conclude=False)

    assert analysis.questions == ["¿Quién?", "¿Cuándo?", "¿Cómo?"]
    assert model.calls[0]["json_schema"] == SCHEMA
    assert model.calls[0]["messages"][0].role == ModelRole.SYSTEM


def test_requirements_are_cleaned() -> None:
    model = FakeModel(reply(requirements=[REQ], out_of_scope=["Pagos", ""]))

    analysis = RequirementsAgent(model).analyze("Idea", [], must_conclude=False)

    assert analysis.requirements[0].title == "Reserva"
    assert analysis.requirements[0].acceptance_criteria == ["uno"]
    assert analysis.out_of_scope == ["Pagos"]


def test_previous_answers_and_the_final_instruction_reach_the_model() -> None:
    model = FakeModel(reply(requirements=[REQ]))
    rounds = [QuestionRound(["¿Quién usa la app?"], ["Jugadores"])]

    RequirementsAgent(model).analyze("Idea", rounds, must_conclude=True, feedback="Más corto")

    texts = [m.content for m in model.calls[0]["messages"]]
    assert any("Respuesta: Jugadores" in t for t in texts)
    assert any("Más corto" in t for t in texts)
    assert "Ya no hagas más preguntas" in texts[-1]


def test_questions_are_ignored_when_the_agent_must_conclude() -> None:
    model = FakeModel(reply(questions=["¿Otra?"]), reply(requirements=[REQ]))

    analysis = RequirementsAgent(model).analyze("Idea", [], must_conclude=True)

    assert analysis.questions == []
    assert len(analysis.requirements) == 1
    assert len(model.calls) == 2


def test_an_unusable_answer_is_retried_then_reported() -> None:
    model = FakeModel("no es json", reply())

    with pytest.raises(ModelUnavailable):
        RequirementsAgent(model).analyze("Idea", [], must_conclude=False)
    assert len(model.calls) == 2
