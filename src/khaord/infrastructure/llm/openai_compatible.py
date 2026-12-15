from collections.abc import Mapping, Sequence
from typing import Any, Literal

import httpx

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage

_PROBE_TIMEOUT_SECONDS = 2.0


class OpenAICompatibleLanguageModel:
    """Chat completions over the OpenAI-compatible API.

    Groq, DeepSeek, Google AI Studio, OpenRouter, Mistral and Ollama (`/v1`) all speak it, so one
    client serves every agent; only the base URL, key and model change.

    `json_mode="schema"` asks for Groq's strict JSON schema. DeepSeek answers JSON with
    `json_mode="object"` (`response_format.type = json_object`) and thinking turned off, so the
    completion is the JSON itself and not a reasoning trace.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        api_key: str = "",
        requires_key: bool = False,
        json_mode: Literal["schema", "object"] = "schema",
        max_completion_tokens: int | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._model = model
        self._json_mode = json_mode
        self._max_completion_tokens = max_completion_tokens
        self._missing_key = requires_key and not api_key
        headers = {"Content-Type": "application/json", "User-Agent": "khaord-server"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers=headers,
            timeout=timeout_seconds,
            transport=transport,
        )

    def complete(
        self,
        messages: Sequence[ModelMessage],
        json_schema: Mapping[str, Any] | None = None,
    ) -> str:
        if not messages:
            raise ModelUnavailable("At least one message is required")
        if self._missing_key:
            raise ModelUnavailable("The API key for this model is not configured in .env")

        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role.value, "content": m.content} for m in messages],
        }
        if self._max_completion_tokens is not None:
            body["max_completion_tokens"] = self._max_completion_tokens
        if json_schema is not None:
            if self._json_mode == "object":
                body["response_format"] = {"type": "json_object"}
                body["thinking"] = {"type": "disabled"}
            else:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "response", "schema": dict(json_schema), "strict": True},
                }

        try:
            response = self._client.post("chat/completions", json=body)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ModelUnavailable(
                f"The model provider answered {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelUnavailable("The model provider did not answer") from exc

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelUnavailable("The model provider returned an unexpected response") from exc
        if not isinstance(content, str) or not content.strip():
            raise ModelUnavailable("The model provider returned an empty completion")
        return content

    def available(self) -> bool:
        if self._missing_key:
            return False
        try:
            response = self._client.get("models", timeout=_PROBE_TIMEOUT_SECONDS)
        except httpx.HTTPError:
            return False
        return response.status_code == 200
