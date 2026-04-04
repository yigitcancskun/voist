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
    openai_model: str = "gpt-5.4-mini"
    judge_model: str = "gpt-5.4"
    agent_profile: str = "turkish_banking"
    agent_display_name: str = "Turkish Banking Agent"
    agent_bank_name: str = "Demo Bank"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/big_brother",
        validation_alias=AliasChoices("DATABASE_URL"),
    )

    provider_api_key: str | None = Field(default=None, validation_alias=AliasChoices("PROVIDER_API_KEY"))
    provider_tts_url: str = "https://tts.example.com/synthesize"
    provider_stt_url: str = "https://stt.example.com/transcribe"
    provider_tts_model_id: str = "00000000-0000-0000-0000-000000000001"
    provider_tts_avaz2_model_id: str = "00000000-0000-0000-0000-000000000002"
    provider_tts_speaker_id: int = 0
    provider_tts_diffusion_steps: int = 5
    provider_tts_embedding_scale: float = 1.0

    emotion_model_id: str = "SeaBenSea/hubert-large-turkish-speech-emotion-recognition"
    emotion_weight: int = 20
    prefix_response_sla_ms: int = 150
    default_stt_confidence_weight: float = 0.3
    default_emotion_delta_threshold: int = 15
    default_max_sequential_errors: int = 2

    rag_context_limit: int = 4
    bootstrap_iterations: int = 200

    @property
    def resolved_database_url(self) -> str:
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
