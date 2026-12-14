import json

import httpx
import pytest

from khaord.application.exceptions import ModelUnavailable
from khaord.application.model import ModelMessage, ModelRole
from khaord.infrastructure.llm.openai_compatible import OpenAICompatibleLanguageModel

MESSAGES = [ModelMessage(ModelRole.USER, "Hola")]


def model_with(handler, **kwargs) -> OpenAICompatibleLanguageModel:
    return OpenAICompatibleLanguageModel(
        base_url="https://provider.test/v1",
        model="some-model",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def test_sends_the_key_model_and_schema_and_returns_the_content() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    model = model_with(handler, api_key="secret", requires_key=True)
    content = model.complete(MESSAGES, json_schema={"type": "object"})

    assert content == '{"ok": true}'
    assert seen["url"] == "https://provider.test/v1/chat/completions"
    assert seen["auth"] == "Bearer secret"
    assert seen["body"]["model"] == "some-model"
    assert seen["body"]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert "thinking" not in seen["body"]
    assert "max_completion_tokens" not in seen["body"]


def test_sends_the_completion_cap_when_one_is_set() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    model = model_with(handler, max_completion_tokens=4096)
    assert model.complete(MESSAGES) == "ok"
    assert seen["body"]["max_completion_tokens"] == 4096


def test_json_object_mode_disables_thinking_and_skips_the_schema() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    model = model_with(handler, api_key="secret", requires_key=True, json_mode="object")
    content = model.complete(MESSAGES, json_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}})

    assert content == '{"ok": true}'
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["thinking"] == {"type": "disabled"}
    assert "json_schema" not in seen["body"]


def test_a_missing_key_fails_without_calling_the_provider() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("the provider must not be called")

    model = model_with(handler, requires_key=True)

    with pytest.raises(ModelUnavailable, match="API key"):
        model.complete(MESSAGES)
    assert model.available() is False


@pytest.mark.parametrize(
    "response",
    [httpx.Response(429, json={}), httpx.Response(200, json={"choices": []}), httpx.Response(200, json={"choices": [{"message": {"content": ""}}]})],
)
def test_provider_errors_become_model_unavailable(response: httpx.Response) -> None:
    model = model_with(lambda request: response)

    with pytest.raises(ModelUnavailable):
        model.complete(MESSAGES)


def test_available_checks_the_models_endpoint() -> None:
    model = model_with(lambda request: httpx.Response(200 if request.url.path.endswith("/models") else 404))

    assert model.available() is True
