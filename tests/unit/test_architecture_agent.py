import json

import pytest

from khaord.application.exceptions import ModelUnavailable
from khaord.infrastructure.ollama.agents.architecture import SCHEMA, ArchitectureAgent

REQUIREMENTS = [
    {"code": "RF-01", "kind": "requirement", "title": "Reservas", "description": "Reservar canchas", "priority": "alta"},
    {"code": "FA-01", "kind": "out_of_scope", "title": "Pagos en línea"},
]
RESEARCH = {"summary": "Hay apps de reservas.", "technologies": [{"name": "PostgreSQL", "category": "base de datos"}]}


def plan(**changes) -> str:
    base = {
        "summary": "Sesiones y reservas en una sola app.",
        "stack": [{"name": "PostgreSQL", "role": "base de datos", "reason": "Horarios"}],
        "screens": [{"name": "Reservas", "purpose": "Elegir horario", "covers": ["RF-01", "  "]}],
        "entities": [
            {
                "name": "Reserva",
                "purpose": "Un horario tomado",
                "fields": [{"name": "inicio", "type": "fecha", "notes": ""}],
                "relations": [{"to": "Cancha", "label": "pertenece a"}],
            }
        ],
        "database": {"kind": "relacional", "engine": "PostgreSQL", "reason": "Los horarios se cruzan entre tablas."},
        "endpoints": [
            {"method": "POST", "path": "/reservas", "purpose": "Crea una reserva", "auth": True},
            {"method": "GET", "path": "reservas", "purpose": "sin barra", "auth": False},
        ],
        "decisions": [{"title": "Sin pagos", "choice": "No hay checkout", "reason": "Está fuera de alcance"}],
    }
    return json.dumps(base | changes)


class FakeModel:
    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.calls: list[dict] = []

    def complete(self, messages, json_schema=None) -> str:
        self.calls.append({"messages": list(messages), "json_schema": json_schema})
        return self.answers.pop(0)


def test_designs_from_requirements_and_research_and_drops_a_bad_path() -> None:
    model = FakeModel("```json\n" + plan() + "\n```")

    result = ArchitectureAgent(model).design("Canchas de pádel", REQUIREMENTS, RESEARCH)

    assert model.calls[0]["json_schema"] == SCHEMA
    prompt = model.calls[0]["messages"][1].content
    assert "RF-01 Reservas (alta)" in prompt
    assert "Fuera de alcance: Pagos en línea" in prompt
    assert "Hay apps de reservas." in prompt
    assert result.content["endpoints"] == [
        {"method": "POST", "path": "/reservas", "purpose": "Crea una reserva", "auth": True}
    ]
    assert result.content["screens"][0]["covers"] == ["RF-01"]
    assert result.content["database"]["kind"] == "relacional"
    assert result.content["entities"][0]["relations"] == [{"to": "Cancha", "label": "pertenece a"}]


def test_a_change_note_is_part_of_the_request() -> None:
    model = FakeModel(plan())

    ArchitectureAgent(model).design("Canchas", REQUIREMENTS, RESEARCH, "falta la tabla de canchas")

    assert "falta la tabla de canchas" in model.calls[0]["messages"][1].content


def test_retries_a_broken_answer_then_keeps_the_next() -> None:
    model = FakeModel("no es json", plan())

    result = ArchitectureAgent(model).design("Canchas", REQUIREMENTS, RESEARCH)

    assert len(model.calls) == 2
    assert result.content["summary"].startswith("Sesiones")


def test_two_unusable_answers_fail() -> None:
    model = FakeModel(plan(summary="  "), plan(stack=[]))

    with pytest.raises(ModelUnavailable):
        ArchitectureAgent(model).design("Canchas", REQUIREMENTS, RESEARCH)
