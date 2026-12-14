from typing import Literal

from khaord.config import settings
from khaord.infrastructure.llm.openai_compatible import OpenAICompatibleLanguageModel

Provider = Literal["groq", "ollama"]


def build_language_model(provider: Provider, model: str) -> OpenAICompatibleLanguageModel:
    """The client for one agent, from its provider and model in .env."""
    if provider == "groq":
        return OpenAICompatibleLanguageModel(
            base_url=settings.groq_base_url,
            model=model,
            timeout_seconds=settings.llm_timeout_seconds,
            api_key=settings.groq_api_key,
            requires_key=True,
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
