import json

import pytest

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import WebPage
from khaord.infrastructure.ollama.agents.research import QUERIES, SCHEMA, ResearchAgent

REQUIREMENTS = [
    {"code": "RF-01", "kind": "requirement", "title": "Reservas", "description": "Reservar canchas", "priority": "alta"},
    {"code": "FA-01", "kind": "out_of_scope", "title": "Pagos en línea"},
]
PAGES = [
    WebPage("HayCancha", "https://www.haycancha.app/", "Reserva canchas en Colombia. " + "x" * 2000),
    WebPage("RegateApp", "https://regateapp.com/", "Arma equipos y reserva."),
    WebPage("Blog", "https://blog.example.com/canchas", "Riesgos de pagos en línea."),
]


def report(**changes) -> str:
    base = {
        "summary": "Hay apps de reservas.",
        "similar_products": [
            {"name": "HayCancha", "url": "https://www.haycancha.app", "description": "Reservas", "takeaway": "Pago en línea"},
            {"name": "Inventada", "url": "https://no-existe.example/", "description": "?", "takeaway": "?"},
        ],
        "technologies": [{"name": "PostgreSQL", "category": "base de datos", "reason": "Horarios"}],
        "risks": [{"title": "Datos personales", "description": "Teléfonos", "mitigation": "Privacidad"}],
        "source_urls": ["https://www.haycancha.app/", "https://regateapp.com", "https://inventada.example/"],
    }
    return json.dumps(base | changes)


class FakeModel:
    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.calls: list[dict] = []

    def complete(self, messages, json_schema=None) -> str:
        self.calls.append({"messages": list(messages), "json_schema": json_schema})
        return self.answers.pop(0)

    def available(self) -> bool:
        return True


class FakeSearcher:
    """Every query returns the same pages, so the agent must drop the repeats."""

    def __init__(self) -> None:
        self.queries: list[tuple[str, int]] = []

    def search(self, query: str, max_results: int) -> list[WebPage]:
        self.queries.append((query, max_results))
        return PAGES


def test_searches_then_structures_keeping_only_found_links() -> None:
    model, searcher = FakeModel(report()), FakeSearcher()

    findings = ResearchAgent(model, searcher).research("Canchas   de\nfútbol " + "y" * 500, REQUIREMENTS)

    assert len(searcher.queries) == len(QUERIES) == 3
    assert searcher.queries[0][0].startswith("aplicaciones y sitios web similares a: Canchas de fútbol yyy")
    assert all(len(query) < 300 for query, _ in searcher.queries)
    assert len(model.calls) == 1 and model.calls[0]["json_schema"] == SCHEMA
    prompt = model.calls[0]["messages"][1].content
    assert "RF-01 Reservas (alta)" in prompt and "Fuera de alcance: Pagos en línea" in prompt
    assert prompt.count("https://www.haycancha.app/") == 1  # repeated results are sent once
    assert "x" * 600 not in prompt  # each result is cut short
    products = findings.content["similar_products"]
    assert products[0]["url"] == "https://www.haycancha.app"
    assert products[1]["url"] == ""  # no search returned it, so it could be made up
    assert [s.url for s in findings.sources] == ["https://www.haycancha.app/", "https://regateapp.com/"]
    assert findings.searched_web is True


def test_without_listed_sources_keeps_every_result() -> None:
    findings = ResearchAgent(FakeModel(report(source_urls=[])), FakeSearcher()).research("Canchas", REQUIREMENTS)

    assert [s.url for s in findings.sources] == [p.url for p in PAGES]


def test_without_a_searcher_it_says_so_and_has_no_sources() -> None:
    model = FakeModel(report())

    findings = ResearchAgent(model, None).research("Canchas", REQUIREMENTS)

    assert "No hubo búsqueda web" in model.calls[0]["messages"][1].content
    assert findings.searched_web is False
    assert findings.sources == []
    assert all(p["url"] == "" for p in findings.content["similar_products"])


def test_retries_once_then_gives_up() -> None:
    model = FakeModel("no es json", report(summary=" "))

    with pytest.raises(ModelUnavailable):
        ResearchAgent(model, FakeSearcher()).research("Canchas", REQUIREMENTS)
    assert len(model.calls) == 2
