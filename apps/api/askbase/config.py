from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import quote, urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3] if len(Path(__file__).parents) > 3 else Path("/")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / ".env", ".env"), extra="ignore")

    llm_provider: Literal["anthropic", "openai", "offline"] = "anthropic"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    anthropic_strong_model: str = "claude-opus-5-6"
    anthropic_fast_model: str = "claude-haiku-5-5"
    openai_strong_model: str = "gpt-6.2-sol"
    openai_fast_model: str = "gpt-6-luna"

    reranker: Literal["none", "cross_encoder", "llm"] = "cross_encoder"
    models_dir: Path = Path(__file__).resolve().parents[1] / "models"

    # Left empty, this is the admin URL with the app role's name and password in it.
    database_url: str = ""
    database_admin_url: str = "postgresql://askbase:askbase@localhost:5432/askbase"
    app_db_password: str = "askbase_app"  # noqa: S105 - local default, overridden by env
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = Field(default="change-me-change-me-change-me-change-me", min_length=32)
    jwt_ttl_hours: int = 12
    allow_signup: bool = True
    environment: Literal["development", "production"] = "development"
    # Runs the ingestion worker inside the API process, for hosts with a single small service.
    embedded_worker: bool = False

    demo_member_email: str = "demo@trailhead.example"
    demo_member_password: str = "trailhead-demo"  # noqa: S105 - public demo login
    demo_owner_password: str = "trailhead-owner"  # noqa: S105 - local default
    seed_dir: Path = REPO_ROOT / "data" / "seed"

    rate_limit_per_minute: int = 20
    default_monthly_token_budget: int = 3_000_000
    global_monthly_usd_cap: float = 25.0

    chunk_tokens: int = 480
    chunk_overlap_tokens: int = 60
    max_upload_bytes: int = 10 * 1024 * 1024

    @model_validator(mode="after")
    def fill_database_url(self) -> Self:
        if not self.database_url:
            admin = urlsplit(self.database_admin_url)
            host = admin.netloc.rpartition("@")[2]
            login = f"askbase_app:{quote(self.app_db_password, safe='')}"
            self.database_url = admin._replace(netloc=f"{login}@{host}").geturl()
        return self

    def check_production(self) -> None:
        """Refuse to start in production with the published defaults."""
        if self.environment != "production":
            return
        if self.jwt_secret.startswith("change-me"):
            raise RuntimeError("JWT_SECRET still has its default value")
        if self.demo_owner_password == "trailhead-owner":  # noqa: S105
            raise RuntimeError("DEMO_OWNER_PASSWORD still has its default value")
        if self.app_db_password == "askbase_app":  # noqa: S105
            raise RuntimeError("APP_DB_PASSWORD still has its default value")


@lru_cache
def get_settings() -> Settings:
    return Settings()
