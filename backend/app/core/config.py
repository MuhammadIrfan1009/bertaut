from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "bertaut"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Database: defaults to local SQLite for friction-free dev; set postgresql+psycopg://... in prod
    database_url: str = "sqlite:///./bertaut_dev.db"

    # CORS
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    # Security & secrets
    secret_key: str = "dev-insecure-secret-change-in-production"
    guest_session_ttl_hours: int = 24
    report_download_ttl_seconds: int = 300

    # Upload limits
    max_upload_size_bytes: int = 5 * 1024 * 1024  # 5 MB
    max_pdf_pages: int = 10
    storage_dir: str = "./storage"

    # Rate limits (per window)
    rate_limit_window_seconds: int = 60
    rate_limit_guest_sessions: int = 30
    rate_limit_uploads: int = 20

    # LLM Adapter (stub by default; set llm_provider=gemini or openai + api key when ready)
    llm_provider: Literal["stub", "gemini", "openai"] = "stub"
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = 20.0

    # Scoring & parser versioning
    score_version: str = "v1"
    parser_version: str = "v1"
    taxonomy_version: str = "v1"

    @property
    def resolved_storage_path(self) -> Path:
        path = Path(self.storage_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
