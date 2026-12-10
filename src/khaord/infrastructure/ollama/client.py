from collections.abc import Mapping, Sequence
from typing import Any

import httpx
from ollama import Client, ResponseError

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage
from khaord.config import settings

_PROBE_TIMEOUT_SECONDS = 2.0
_UNAVAILABLE = (
    ConnectionError,
    OSError,
    TimeoutError,
    ResponseError,
    httpx.HTTPError,
)


class OllamaLanguageModel:
    """Ollama runtime shared by every agent. New agents must use this client, not their own host."""

    def __init__(self, base_url: str, model: str, timeout_seconds: float) -> None:
        self._model_name = model
        self._base_url = base_url
        self._client = Client(host=base_url, timeout=timeout_seconds)

    def complete(
        self,
        messages: Sequence[ModelMessage],
        json_schema: Mapping[str, Any] | None = None,
    ) -> str:
        if not messages:
            raise ModelUnavailable("At least one message is required")
        payload = [{"role": message.role.value, "content": message.content} for message in messages]
        try:
            response = self._client.chat(
                model=self._model_name,
                messages=payload,
                stream=False,
                format=dict(json_schema) if json_schema is not None else None,
            )
        except _UNAVAILABLE as exc:
            raise ModelUnavailable("Ollama did not return a completion") from exc
        content = response.message.content
        if not content:
            raise ModelUnavailable("Ollama returned an empty completion")
        return content

    def available(self) -> bool:
        probe = Client(host=self._base_url, timeout=_PROBE_TIMEOUT_SECONDS)
        try:
            probe.list()
        except _UNAVAILABLE:
            return False
        finally:
            probe.close()
        return True


language_model = OllamaLanguageModel(
    base_url=settings.ollama_base_url,
    model=settings.ollama_model,
    timeout_seconds=settings.ollama_timeout_seconds,
)
