from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "voist API"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    web_origin: str = "http://localhost:3000"

    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    judge_model: str = "gpt-4.1-mini"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/big_brother",
        validation_alias=AliasChoices("DATABASE_URL"),
    )
    sqlite_database_url: str = "sqlite+aiosqlite:///./big_brother.db"

    emotion_model_id: str = "SeaBenSea/hubert-large-turkish-speech-emotion-recognition"
    emotion_weight: int = 20
    prefix_response_sla_ms: int = 150
    handoff_base_threshold: int = 20
    handoff_anger_weight: int = 18
    handoff_error_weight: int = 12
    handoff_stt_confidence_floor: float = 0.65

    rag_context_limit: int = 4
    bootstrap_iterations: int = 200

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or self.sqlite_database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
