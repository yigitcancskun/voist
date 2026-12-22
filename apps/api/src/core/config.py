from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "apps" / "api" / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "voist API"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    web_origin: str = "http://localhost:3000"

    # Wiro: dil modeli, konuşma tanıma ve ses üretimi tek anahtarla.
    wiro_api_key: str | None = None
    wiro_api_secret: str | None = None
    wiro_api_url: str = "https://api.wiro.ai/v1"
    wiro_stt_model: str = "openai/whisper-large-v3-turbo-turkish"
    wiro_tts_model: str = "canberkkkkkk/ema-lightning"
    wiro_timeout_seconds: float = 60.0
    llm_base_url: str = "https://llm.wiro.ai/v1"
    llm_model: str = "openai/gpt-5-4-mini"
    # Her ara transkript ayrı bir ücretli STT işi olduğu için kapalı.
    stt_partial_enabled: bool = False

    # Wiro embedding sunmuyor. Boş bırakılırsa basit bir hash vektörü kullanılır.
    embedding_api_key: str | None = None
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    agent_profile: str = "turkish_banking"
    agent_display_name: str = "Turkish Banking Agent"
    agent_bank_name: str = "Demo Bank"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/voist",
        validation_alias=AliasChoices("DATABASE_URL"),
    )

    audio_storage_path: str = str(REPO_ROOT / "data" / "audio")
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_rag_collection: str = "rag_documents"
    qdrant_conversation_collection: str = "conversation_turns"

    rtc_enabled: bool = True
    vad_provider: str = "silero"
    silero_vad_enabled: bool = True
    silero_vad_frame_ms: int = 32
    silero_vad_start_threshold: float = 0.52
    silero_vad_end_threshold: float = 0.35
    silero_vad_positive_frames_required: int = 2
    silero_vad_pre_roll_ms: int = 220
    silero_vad_min_silence_ms: int = 1100
    silero_vad_max_utterance_ms: int = 12000
    firered_vad_model_dir: str = str(REPO_ROOT / "data" / "models" / "FireRedVAD")
    firered_vad_use_gpu: bool = False
    firered_vad_speech_threshold: float = 0.3
    firered_vad_smooth_window_size: int = 5
    firered_vad_pad_start_frame: int = 5
    firered_vad_min_speech_frame: int = 8
    firered_vad_max_speech_frame: int = 2000
    firered_vad_min_silence_frame: int = 20
    firered_vad_chunk_max_frame: int = 30000
    toxicity_enabled: bool = False
    toxicity_model_id: str = "cagrigungor/turkishtoxic-classifier"
    toxicity_onnx_path: str = str(REPO_ROOT / "data" / "models" / "turkishtoxic-classifier.onnx")
    toxicity_max_length: int = 256
    toxicity_trigger_score: float = 0.85
    toxicity_intent_severity_multiplier: float = 3.0

    rag_context_limit: int = 4

    @property
    def llm_api_key(self) -> str | None:
        # "Signature" tipi Wiro projeleri LLM için anahtarı "key:secret" biçiminde ister.
        if self.wiro_api_key and self.wiro_api_secret:
            return f"{self.wiro_api_key}:{self.wiro_api_secret}"
        return self.wiro_api_key

    @property
    def resolved_database_url(self) -> str:
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
