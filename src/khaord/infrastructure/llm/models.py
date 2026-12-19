from typing import Literal

from khaord.config import settings
from khaord.infrastructure.llm.openai_compatible import OpenAICompatibleLanguageModel

Provider = Literal["groq", "ollama", "deepseek", "gemini"]

#: DeepSeek's architecture call reads the whole requirements list and the research report.
_DEEPSEEK_TIMEOUT_SECONDS = 120.0


def build_language_model(
    provider: Provider,
    model: str,
    *,
    max_completion_tokens: int | None = None,
    timeout_seconds: float | None = None,
) -> OpenAICompatibleLanguageModel:
    """The client for one agent, from its provider and model in .env."""
    if provider == "groq":
        return OpenAICompatibleLanguageModel(
            base_url=settings.groq_base_url,
            model=model,
            timeout_seconds=settings.llm_timeout_seconds,
            api_key=settings.groq_api_key,
            requires_key=True,
            max_completion_tokens=max_completion_tokens,
        )
    if provider == "gemini":
        return OpenAICompatibleLanguageModel(
            base_url=settings.gemini_base_url,
            model=model,
            timeout_seconds=timeout_seconds or settings.llm_timeout_seconds,
            api_key=settings.gemini_api_key,
            requires_key=True,
            max_completion_tokens=max_completion_tokens,
        )
    if provider == "deepseek":
        return OpenAICompatibleLanguageModel(
            base_url=settings.deepseek_base_url,
            model=model,
            timeout_seconds=_DEEPSEEK_TIMEOUT_SECONDS,
            api_key=settings.deepseek_api_key,
            requires_key=True,
            json_mode="object",
        )
    return OpenAICompatibleLanguageModel(
        base_url=f"{settings.ollama_base_url}/v1",
        model=model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )


requirements_language_model = build_language_model(
    settings.requirements_provider,
    settings.requirements_model,
)

research_language_model = build_language_model(
    settings.research_provider,
    settings.research_model,
)

#: A full plan (screens, data, API) does not fit Groq's default completion cap, so the provider
#: cuts the JSON and rejects it. 4096 leaves room for that document on the free tier.
architecture_language_model = build_language_model(
    settings.architecture_provider,
    settings.architecture_model,
    max_completion_tokens=4096 if settings.architecture_provider == "groq" else None,
)


def _development_model(provider: Provider, model: str) -> tuple[str, OpenAICompatibleLanguageModel]:
    # On Groq a file plus its context must fit the free 8,000 tokens a minute.
    cap = 4096 if provider == "groq" else None
    return f"{provider}/{model}", build_language_model(provider, model, max_completion_tokens=cap)


#: Tried in order on every call: the main model first, then the fallback.
development_language_models = [_development_model(settings.development_provider, settings.development_model)]
if settings.development_fallback_provider != "none":
    development_language_models.append(
        _development_model(settings.development_fallback_provider, settings.development_fallback_model)
    )

def _qa_model(provider: Provider, model: str) -> tuple[str, OpenAICompatibleLanguageModel]:
    if provider == "groq":
        # Request and answer must fit Groq's free 8,000 tokens a minute.
        return f"{provider}/{model}", build_language_model(provider, model, max_completion_tokens=3072)
    # One review can think for a while. 180s and a wide completion leave room for the JSON after that.
    return f"{provider}/{model}", build_language_model(
        provider, model, max_completion_tokens=8192, timeout_seconds=180.0
    )


#: Tried in order on every review: the main model first, then the fallback.
qa_language_models = [_qa_model(settings.qa_provider, settings.qa_model)]
if settings.qa_fallback_provider != "none":
    qa_language_models.append(_qa_model(settings.qa_fallback_provider, settings.qa_fallback_model))
