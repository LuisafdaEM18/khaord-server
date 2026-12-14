import httpx

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import WebPage
from khaord.config import settings

_TIMEOUT_SECONDS = 30.0


class TavilyWebSearcher:
    """Web search over Tavily's API. A basic search costs one of the 1,000 free monthly credits."""

    def __init__(self, api_key: str, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": "khaord-server"},
            timeout=_TIMEOUT_SECONDS,
            transport=transport,
        )

    def search(self, query: str, max_results: int) -> list[WebPage]:
        try:
            response = self._client.post(
                "search",
                json={"query": query, "search_depth": "basic", "max_results": max_results},
            )
            response.raise_for_status()
            results = response.json()["results"]
        except httpx.HTTPStatusError as exc:
            raise ModelUnavailable(f"The web search service answered {exc.response.status_code}") from exc
        except httpx.HTTPError as exc:
            raise ModelUnavailable("The web search service did not answer") from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise ModelUnavailable("The web search service returned an unexpected response") from exc

        pages = []
        for result in results if isinstance(results, list) else []:
            url = (result or {}).get("url")
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                pages.append(
                    WebPage(
                        title=str(result.get("title") or url).strip(),
                        url=url,
                        content=str(result.get("content") or "").strip(),
                    )
                )
        return pages


#: None when there is no key: the research agent then writes its report without searching.
web_searcher = (
    TavilyWebSearcher(settings.tavily_api_key, settings.tavily_base_url) if settings.tavily_api_key else None
)
