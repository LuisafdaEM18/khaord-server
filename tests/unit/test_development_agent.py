import json
from dataclasses import replace

import pytest

from khaord.application.development import Brief, CodePlan, PlannedFile
from khaord.application.exceptions import ModelUnavailable
from khaord.infrastructure.ollama.agents.development import PLAN_SCHEMA, DevelopmentAgent, safe_path, strip_fences

BRIEF = Brief(
    idea="Reservas de canchas",
    requirements=[{"code": "RF-01", "kind": "requirement", "title": "Reservar", "description": "Reservar una cancha"}],
    architecture={"summary": "Express y React"},
    note="Usa SQLite",
)
PLAN = CodePlan("App", [PlannedFile("backend/db.js", "Base de datos"), PlannedFile("backend/server.js", "Servidor")], [])


def plan_json(**changes) -> str:
    base = {
        "summary": "App de reservas.",
        "files": [
            {"path": "backend/db.js", "purpose": "Base de datos", "depends_on": []},
            {"path": "/backend/server.js", "purpose": "Servidor", "depends_on": ["backend/db.js", "frontend/later.js"]},
            {"path": "../etc/passwd", "purpose": "No", "depends_on": []},
            {"path": "README.md", "purpose": "Se escribe aparte", "depends_on": []},
            {"path": "backend/db.js", "purpose": "Repetido", "depends_on": []},
            {"path": "frontend/later.js", "purpose": "Pantalla", "depends_on": []},
        ],
        "run_steps": ["npm install", " "],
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


def test_plan_keeps_only_safe_unique_paths_and_earlier_dependencies() -> None:
    model = Model(plan_json())

    plan = DevelopmentAgent([("gemini/x", model)]).plan(BRIEF)

    assert model.calls[0]["json_schema"] == PLAN_SCHEMA
    assert "Usa SQLite" in model.calls[0]["messages"][1].content
    assert [f.path for f in plan.files] == ["backend/db.js", "backend/server.js", "frontend/later.js"]
    assert plan.files[1].depends_on == ["backend/db.js"]  # a later file can't be read yet
    assert plan.run_steps == ["npm install"]


def test_a_revision_accepts_one_file_and_keeps_a_dependency_from_the_previous_version() -> None:
    raw = json.dumps({
        "summary": "Corrige la validación.",
        "files": [{"path": "backend/server.js", "purpose": "Valida", "depends_on": ["backend/db.js"]}],
        "run_steps": ["npm start"],
    })
    model = Model(raw)
    brief = replace(
        BRIEF,
        revise=True,
        previous=(("backend/db.js", "const db = 1\n", "gemini/x"), ("backend/server.js", "const old = 1\n", "gemini/x")),
    )

    plan = DevelopmentAgent([("gemini/x", model)]).plan(brief)

    assert [file.path for file in plan.files] == ["backend/server.js"]
    assert plan.files[0].depends_on == ["backend/db.js"]
    sent = model.calls[0]["messages"][1].content
    assert "No armes una aplicación nueva." in sent
    assert "- backend/db.js" in sent


def test_a_revision_sends_the_current_file_and_asks_to_keep_what_works() -> None:
    model = Model("const fixed = 1\n")
    server = PlannedFile("backend/server.js", "Valida")
    brief = replace(BRIEF, revise=True, previous=(("backend/server.js", "const old = 1\n", "gemini/x"),))

    written = DevelopmentAgent([("gemini/x", model)]).write(brief, PLAN, server, {})

    prompt = model.calls[0]["messages"]
    assert "consérvalo y cambia solo lo que piden los hallazgos" in prompt[0].content
    assert "Versión actual de `backend/server.js`:\nconst old = 1" in prompt[1].content
    assert written.content == "const fixed = 1\n"


def test_write_sends_the_dependencies_strips_fences_and_names_the_model() -> None:
    model = Model("```javascript\nconst db = require('./db')\n```")
    server = PlannedFile("backend/server.js", "Servidor", depends_on=["backend/db.js"])

    written = DevelopmentAgent([("gemini/x", model)]).write(BRIEF, PLAN, server, {"backend/db.js": "module.exports = {}"})

    prompt = model.calls[0]["messages"][1].content
    assert "--- backend/db.js\nmodule.exports = {}" in prompt
    assert "Escribe ahora `backend/server.js`" in prompt
    assert model.calls[0]["json_schema"] is None
    assert written.content == "const db = require('./db')\n"
    assert written.model == "gemini/x"


def test_falls_back_to_the_next_model_and_waits_when_all_fail() -> None:
    waits: list[float] = []
    gemini = Model(ModelUnavailable("429"), ModelUnavailable("429"), "// listo")
    groq = Model("// de groq")
    agent = DevelopmentAgent([("gemini/x", gemini), ("groq/y", groq)], sleep=waits.append, wait_seconds=7)
    file = PlannedFile("a.js", "Archivo")

    first = agent.write(BRIEF, PLAN, file, {})  # gemini fails, groq answers
    assert (first.model, first.content) == ("groq/y", "// de groq\n")
    assert waits == []

    groq.answers = [ModelUnavailable("429")]
    second = agent.write(BRIEF, PLAN, file, {})  # both fail, wait, gemini answers
    assert (second.model, waits) == ("gemini/x", [7])


def test_gives_up_after_every_round() -> None:
    waits: list[float] = []
    agent = DevelopmentAgent([("gemini/x", Model(*[ModelUnavailable("429")] * 3))], sleep=waits.append, rounds=3)

    with pytest.raises(ModelUnavailable, match="No development model answered"):
        agent.write(BRIEF, PLAN, PlannedFile("a.js", "Archivo"), {})
    assert len(waits) == 2


@pytest.mark.parametrize(
    ("path", "expected"),
    [("src/app.js", "src/app.js"), ("/src/app.js", "src/app.js"), ("src\\app.js", "src/app.js"),
     ("../x", None), ("src/../x", None), ("a b.js", None), ("", None), ("src//x", None)],
)
def test_safe_path(path: str, expected: str | None) -> None:
    assert safe_path(path) == expected


def test_strip_fences_leaves_plain_code_alone() -> None:
    assert strip_fences("print('hola')") == "print('hola')\n"
