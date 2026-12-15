from typing import Literal

from khaord.config import settings
from khaord.infrastructure.llm.openai_compatible import OpenAICompatibleLanguageModel

Provider = Literal["groq", "ollama", "deepseek"]

#: DeepSeek's architecture call reads the whole requirements list and the research report.
_DEEPSEEK_TIMEOUT_SECONDS = 120.0


def build_language_model(
    provider: Provider,
    model: str,
    *,
    max_completion_tokens: int | None = None,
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
