import json

import pytest

from khaord.application.exceptions import ModelUnavailable
from khaord.infrastructure.ollama.agents.qa import SCHEMA, QaAgent, Reader, files_text

REQUIREMENTS = [
    {"code": "RF-01", "kind": "requirement", "title": "Reservar", "description": "Reservar una cancha"},
    {"code": "", "kind": "out_of_scope", "title": "Pagos en línea", "description": ""},
]
FILES = [
    {"path": "src/App.jsx", "content": "export default function App() {}\n", "model": "gemini/x"},
    {"path": "src/styles.css", "content": "body { margin: 0 }\n", "model": "gemini/x"},
]


def review_json(**changes) -> str:
    base = {
        "summary": "Cumple la reserva.",
        "verdict": "aprobar",
        "checks": [{"requirement": "RF-01 Reservar", "status": "cumple", "note": "Hay formulario"}],
        "findings": [{"severity": "baja", "title": "Sin estilos de foco", "where": "src/styles.css", "detail": "No se ve el foco"}],
    }
    return json.dumps(base | changes)


class Model:
    """Answers from a list; an exception in the list is raised instead."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.calls: list[dict] = []

    def complete(self, messages, json_schema=None) -> str:
        self.calls.append({"messages": list(messages), "json_schema": json_schema})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def available(self) -> bool:
        return True


def test_a_review_sends_the_code_with_the_schema_and_records_the_model() -> None:
    model = Model(review_json())

    report = QaAgent([Reader("gemini/flash", model)]).review("Reservas de canchas", REQUIREMENTS, FILES)

    call = model.calls[0]
    assert call["json_schema"] == SCHEMA
    user = call["messages"][1].content
    assert "Reservas de canchas" in user and "--- src/App.jsx" in user and "--- src/styles.css" in user
    assert "RF-01 Reservar" in user and "Pagos en línea" not in user  # out of scope is not checked
    assert report.content["verdict"] == "aprobar"
    assert report.content["findings"][0]["where"] == "src/styles.css"
    assert report.content["model"] == "gemini/flash"


def test_an_answer_wrapped_in_fences_is_still_read() -> None:
    model = Model(f"```json\n{review_json()}\n```")

    report = QaAgent([Reader("gemini/flash", model)]).review("Idea", REQUIREMENTS, FILES)

    assert report.content["summary"] == "Cumple la reserva."


def test_an_invalid_answer_is_asked_again_on_the_same_model() -> None:
    model = Model("no es json", review_json())
    fallback = Model()

    report = QaAgent([Reader("gemini/flash", model), Reader("groq/oss", fallback)]).review("Idea", REQUIREMENTS, FILES)

    assert len(model.calls) == 2
    assert fallback.calls == []
    assert report.content["model"] == "gemini/flash"


def test_two_invalid_answers_move_on_to_the_fallback() -> None:
    main = Model("no es json", review_json(summary=""))
    fallback = Model(review_json(verdict="devolver"))

    report = QaAgent([Reader("gemini/flash", main), Reader("groq/oss", fallback)]).review("Idea", REQUIREMENTS, FILES)

    assert len(main.calls) == 2
    assert report.content["verdict"] == "devolver"
    assert report.content["model"] == "groq/oss"


def test_a_spent_quota_goes_straight_to_the_fallback_with_a_shorter_cut() -> None:
    main = Model(ModelUnavailable("429"))
    fallback = Model(review_json())
    long_file = {"path": "src/Big.jsx", "content": "x" * 50, "model": "gemini/x"}

    report = QaAgent(
        [Reader("gemini/flash", main), Reader("groq/oss", fallback, file_chars=20, total_chars=30)]
    ).review("Idea", REQUIREMENTS, [long_file, *FILES])

    assert len(main.calls) == 1  # not retried: the quota will not come back in a second
    user = fallback.calls[0]["messages"][1].content
    assert "--- src/Big.jsx\n[cortado]\n" + "x" * 20 in user
    assert "x" * 21 not in user
    assert report.content["model"] == "groq/oss"


def test_no_model_answering_is_reported_as_unavailable() -> None:
    main = Model(ModelUnavailable("429"))
    fallback = Model(ModelUnavailable("413"))

    with pytest.raises(ModelUnavailable):
        QaAgent([Reader("gemini/flash", main), Reader("groq/oss", fallback)]).review("Idea", REQUIREMENTS, FILES)


def test_the_agent_needs_a_model() -> None:
    with pytest.raises(ValueError):
        QaAgent([])


def test_files_text_cuts_long_files_and_names_the_ones_that_did_not_fit() -> None:
    files = [
        {"path": "a.js", "content": "a" * 10},
        {"path": "b.js", "content": "b" * 10},
        {"path": "", "content": "sin ruta"},
        {"path": "c.js", "content": "c" * 10},
    ]

    text = files_text(files, file_chars=6, total_chars=10)

    assert "--- a.js\n[cortado]\naaaaaa" in text
    assert "--- b.js\n[cortado]\nbbbb" in text and "bbbbb" not in text
    assert "sin ruta" not in text
    assert text.endswith("Archivos que no entraron en esta revisión: c.js")


def test_files_text_keeps_short_files_whole() -> None:
    text = files_text(FILES, file_chars=1_000, total_chars=10_000)

    assert "[cortado]" not in text and "no entraron" not in text
    assert "export default function App() {}" in text
