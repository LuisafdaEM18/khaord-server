import json

import httpx
import pytest

from khaord.application.exceptions import ModelUnavailable
from khaord.infrastructure.search.tavily import TavilyWebSearcher


def searcher_with(handler) -> TavilyWebSearcher:
    return TavilyWebSearcher("secret", "https://search.test", transport=httpx.MockTransport(handler))


def test_sends_a_basic_search_and_returns_the_pages() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": [
            {"title": "HayCancha", "url": "https://www.haycancha.app/", "content": " Reservas ", "score": 0.9},
            {"title": "Sin enlace", "url": "javascript:void(0)", "content": "x"},
        ]})

    pages = searcher_with(handler).search("canchas", 5)

    assert seen["url"] == "https://search.test/search"
    assert seen["auth"] == "Bearer secret"
    assert seen["body"] == {"query": "canchas", "search_depth": "basic", "max_results": 5}
    assert [(p.title, p.url, p.content) for p in pages] == [("HayCancha", "https://www.haycancha.app/", "Reservas")]


@pytest.mark.parametrize("response", [httpx.Response(432, json={}), httpx.Response(200, json={"nope": []})])
def test_errors_become_model_unavailable(response: httpx.Response) -> None:
    with pytest.raises(ModelUnavailable):
        searcher_with(lambda request: response).search("canchas", 5)
