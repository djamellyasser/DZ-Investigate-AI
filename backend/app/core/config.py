from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ROOT / "backend" / ".env"),
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "DZ-Investigate AI"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = False
    backend_host: str = "0.0.0.0"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    postgres_db: str = "dz_investigate"
    postgres_user: str = "investigator"
    postgres_password: SecretStr = SecretStr("")
    postgres_host: str | None = None
    postgres_port: int | None = Field(default=None, ge=1, le=65535)
    database_url: SecretStr | None = None
    monitoring_database_url: SecretStr | None = None
    toolkit_reader_database_url: SecretStr | None = None
    toolkit_draft_database_url: SecretStr | None = None

    groq_api_key: SecretStr = SecretStr("")
    llm_provider: Literal["groq"] = "groq"
    llm_model: str = "openai/gpt-oss-20b"
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_max_completion_tokens: int = Field(default=1024, gt=0)
    llm_timeout: float = Field(default=30, gt=0)

    def sqlalchemy_url(self) -> URL:
        if self.database_url:
            url = make_url(self.database_url.get_secret_value())
            return url.set(
                host=self.postgres_host or ("localhost" if url.host == "database" else url.host),
                port=self.postgres_port or url.port,
            )
        return URL.create(
            "postgresql+psycopg", username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host or "localhost", port=self.postgres_port or 5432, database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
