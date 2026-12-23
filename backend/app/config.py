"""Typed settings, read from environment variables or the .env file in the repo root."""

from pathlib import Path
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # hide_input_in_errors keeps secret values out of validation error messages.
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", extra="ignore", hide_input_in_errors=True
    )

    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # The assistant uses the local model unless Gemini is switched on here.
    agent_provider: Literal["local", "gemini"] = "local"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "bonsai-2:4b"
    gemini_model: str = "gemini-helium"
    gemini_api_key: SecretStr | None = None
    agent_timeout_seconds: int = 180

    @model_validator(mode="after")
    def _gemini_needs_a_key(self) -> Self:
        key = self.gemini_api_key
        if self.agent_provider == "gemini" and not (key and key.get_secret_value()):
            raise ValueError("AGENT_PROVIDER=gemini needs GEMINI_API_KEY in .env")
        return self

    @property
    def database_url(self) -> URL:
        # URL.create handles special characters and masks the password when printed.
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
