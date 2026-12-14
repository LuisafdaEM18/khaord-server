from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage, ModelRole, WebPage, WebSource
from khaord.application.ports import LanguageModel, WebSearcher
from khaord.application.research import ResearchFindings
from khaord.infrastructure.ollama.agents.base import Agent

_PROMPT = (Path(__file__).resolve().parents[2] / "agents" / "prompts" / "research.md").read_text(
    encoding="utf-8"
)
_ATTEMPTS = 2
_MAX_SOURCES = 12
_RESULTS_PER_QUERY = 5
#: Each result's text is cut to this many characters so the notes fit Groq's free 8,000 tokens a minute.
_SNIPPET_CHARS = 500
_IDEA_CHARS = 200
#: One search per part of the report; {idea} is the project's idea, shortened.
QUERIES = (
    "aplicaciones y sitios web similares a: {idea}",
    "mejores tecnologías para desarrollar una aplicación web de: {idea}",
    "riesgos legales y técnicos de una aplicación de: {idea}",
)
_NO_SEARCH = "No hubo búsqueda web (falta TAVILY_API_KEY). Responde con lo que sepas y sin enlaces."

CATEGORIES = ("frontend", "backend", "base de datos", "autenticación", "pagos", "hosting", "otro")

#: Strict JSON schema sent to the model; the provider rejects any answer that does not match it.
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "similar_products", "technologies", "risks", "source_urls"],
    "properties": {
        "summary": {"type": "string"},
        "similar_products": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "url", "description", "takeaway"],
                "properties": {
                    "name": {"type": "string"},
                    "url": {"type": "string"},
                    "description": {"type": "string"},
                    "takeaway": {"type": "string"},
                },
            },
        },
        "technologies": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "category", "reason"],
                "properties": {
                    "name": {"type": "string"},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "reason": {"type": "string"},
                },
            },
        },
        "risks": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "description", "mitigation"],
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "mitigation": {"type": "string"},
                },
            },
        },
        "source_urls": {"type": "array", "items": {"type": "string"}},
    },
}


class _Product(BaseModel):
    name: str
    url: str
    description: str
    takeaway: str


class _Technology(BaseModel):
    name: str
    category: Literal["frontend", "backend", "base de datos", "autenticación", "pagos", "hosting", "otro"]
    reason: str


class _Risk(BaseModel):
    title: str
    description: str
    mitigation: str


class _Output(BaseModel):
    summary: str
    similar_products: list[_Product]
    technologies: list[_Technology]
    risks: list[_Risk]
    source_urls: list[str]


def _key(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _requirements_text(items: Sequence[dict[str, Any]]) -> str:
    lines = []
    for item in items:
        if item.get("kind") == "out_of_scope":
            lines.append(f"- Fuera de alcance: {item.get('title', '')}")
        else:
            lines.append(f"- {item.get('code', '')} {item.get('title', '')} ({item.get('priority', '')}): {item.get('description', '')}")
    return "\n".join(lines)


class ResearchAgent(Agent):
    """Searches the web about the idea, then turns what it found into a structured report.

    The searches are fixed (similar products, technologies, risks) so each research costs three
    Tavily credits and one model call. Links are kept only if a search really returned them.
    """

    name = "research"

    def __init__(self, model: LanguageModel, searcher: WebSearcher | None) -> None:
        super().__init__(model)
        self._searcher = searcher

    def research(self, idea: str, requirements: Sequence[dict[str, Any]], note: str = "") -> ResearchFindings:
        brief = f"Idea del proyecto:\n{idea}\n\nRequisitos aprobados:\n{_requirements_text(requirements)}"
        pages = self._search(idea) if self._searcher is not None else []
        notes = "\n\n".join(
            f"[{i}] {p.title}\n{p.url}\n{p.content[:_SNIPPET_CHARS]}" for i, p in enumerate(pages, start=1)
        )
        sources = [WebSource(p.title, p.url) for p in pages]
        change = note.strip()
        asked = (
            f"\n\nLa persona ya vio un informe y pide este cambio:\n{change}\nAplícalo. No repitas lo que pidió corregir."
            if change
            else ""
        )

        messages = [
            ModelMessage(ModelRole.SYSTEM, _PROMPT),
            ModelMessage(
                ModelRole.USER,
                f"{brief}\n\nResultados de la búsqueda web:\n{notes or _NO_SEARCH}{asked}",
            ),
        ]
        for _ in range(_ATTEMPTS):
            raw = self.complete(messages, json_schema=SCHEMA)
            try:
                output = _Output.model_validate_json(raw)
            except ValidationError:
                continue
            if output.summary.strip():
                return self._findings(output, sources, searched_web=self._searcher is not None)
        raise ModelUnavailable("The research agent did not return a usable answer")

    def _search(self, idea: str) -> list[WebPage]:
        short = " ".join(idea.split())[:_IDEA_CHARS]
        found: dict[str, WebPage] = {}
        for query in QUERIES:
            for page in self._searcher.search(query.format(idea=short), _RESULTS_PER_QUERY):
                found.setdefault(_key(page.url), page)
        return list(found.values())

    @staticmethod
    def _findings(output: _Output, pages: list[WebSource], *, searched_web: bool) -> ResearchFindings:
        visited = {_key(p.url): p for p in pages}
        chosen = [visited[_key(u)] for u in output.source_urls if _key(u) in visited]
        if not chosen:
            # The model listed none: every result it was given backs the report.
            chosen = pages
        unique = list({_key(p.url): p for p in chosen}.values())[:_MAX_SOURCES]

        content = {
            "summary": output.summary.strip(),
            "similar_products": [
                {
                    "name": p.name.strip(),
                    # A link no search returned could be made up, so it is dropped.
                    "url": p.url.strip() if _key(p.url) in visited else "",
                    "description": p.description.strip(),
                    "takeaway": p.takeaway.strip(),
                }
                for p in output.similar_products
                if p.name.strip()
            ],
            "technologies": [t.model_dump() | {"name": t.name.strip()} for t in output.technologies if t.name.strip()],
            "risks": [r.model_dump() | {"title": r.title.strip()} for r in output.risks if r.title.strip()],
        }
        return ResearchFindings(content=content, sources=unique, searched_web=searched_web)
