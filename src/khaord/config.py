from typing import Literal
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from the environment and an optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "khaord"
    host: str = "0.0.0.0"
    port: int = 8000

    postgres_user: str = "khaord"
    postgres_password: str = "khaord"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "khaord"

    jwt_secret: str = Field(default="change-me-in-local-development-only", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: float = Field(default=120, gt=0)

    # Cloud providers. Each person creates their own key; it lives only in their .env.
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    # Google AI Studio, over its OpenAI-compatible endpoint. Free key at https://aistudio.google.com.
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_timeout_seconds: float = Field(default=60, gt=0)

    # One block per agent: where it runs and which model it uses.
    # Moving an agent to the local Ollama is changing these two values, e.g. ollama + gemma2:9b.
    requirements_provider: Literal["groq", "ollama"] = "groq"
    requirements_model: str = "openai/gpt-oss-120b"
    research_provider: Literal["groq", "ollama"] = "groq"
    research_model: str = "openai/gpt-oss-120b"
    architecture_provider: Literal["groq", "ollama", "deepseek"] = "groq"
    architecture_model: str = "qwen/qwen3.8-27b"
    # Development writes many files, so it runs on Gemini's free tier (generous tokens a minute) and
    # falls back to its own Groq model when Gemini is out of quota. FALLBACK_PROVIDER=none turns it off.
    development_provider: Literal["gemini", "groq", "ollama", "deepseek"] = "gemini"
    development_model: str = "gemini-3.5-flash-lite"
    development_fallback_provider: Literal["gemini", "groq", "ollama", "deepseek", "none"] = "groq"
    development_fallback_model: str = "openai/gpt-oss-20b"
    # QA reads a whole build in one call. Flash (not Lite) has the context; its free quota is small,
    # so a Groq model takes over when it fails, reading a shorter cut of the code.
    qa_provider: Literal["gemini", "groq", "ollama", "deepseek"] = "gemini"
    qa_model: str = "gemini-3.8-flash"
    qa_fallback_provider: Literal["gemini", "groq", "ollama", "deepseek", "none"] = "groq"
    qa_fallback_model: str = "openai/gpt-oss-120b"

    # Web search for the research agent. Free key at https://app.tavily.com (1,000 searches a month).
    # Without it, the agent still writes a report, from the model's own knowledge and without links.
    tavily_api_key: str = ""
    tavily_base_url: str = "https://api.tavily.com"

    @field_validator("jwt_algorithm")
    @classmethod
    def jwt_algorithm_is_hmac(cls, value: str) -> str:
        if not value.startswith("HS"):
            raise ValueError("JWT_ALGORITHM must be an HMAC algorithm such as HS256")
        return value

    @field_validator(
        "ollama_base_url",
        "ollama_model",
        "groq_base_url",
        "deepseek_base_url",
        "gemini_base_url",
        "requirements_model",
        "research_model",
        "architecture_model",
        "development_model",
        "development_fallback_model",
        "qa_model",
        "qa_fallback_model",
    )
    @classmethod
    def ollama_value_is_present(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            raise ValueError("Model settings must not be empty")
        return cleaned

    @property
    def database_url(self) -> str:
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
