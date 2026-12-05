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

    @field_validator("jwt_algorithm")
    @classmethod
    def jwt_algorithm_is_hmac(cls, value: str) -> str:
        if not value.startswith("HS"):
            raise ValueError("JWT_ALGORITHM must be an HMAC algorithm such as HS256")
        return value

    @field_validator("ollama_base_url", "ollama_model")
    @classmethod
    def ollama_value_is_present(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            raise ValueError("Ollama settings must not be empty")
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
