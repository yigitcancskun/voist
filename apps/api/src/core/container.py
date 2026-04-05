from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from src.core.config import Settings
from src.db.session import create_engine, create_session_factory
from src.services.audio_storage import AudioStorageService
from src.services.barge_in import BargeInEngine
from src.services.dpo_builder import DPOBuilderService
from src.services.emotion_analyzer import EmotionAnalyzerService
from src.services.handoff import HandoffService
from src.services.judge import JudgeService
from src.services.llm import LLMService
from src.services.metrics import MetricsService
from src.services.retrieval import RetrievalService
from src.services.runtime_settings import RuntimeSettingsCache
from src.services.session_orchestrator import SessionOrchestrator
from src.services.stt import ProviderSTTAdapter, PassthroughSTTAdapter
from src.services.tts import ProviderTTSService, TTSSimulator
from src.services.vector_store import VectorStoreService


@dataclass(slots=True)
class ServiceContainer:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker
    emotion_analyzer: EmotionAnalyzerService
    stt_adapter: PassthroughSTTAdapter | ProviderSTTAdapter
    tts_service: TTSSimulator | ProviderTTSService
    llm_service: LLMService
    audio_storage: AudioStorageService
    vector_store: VectorStoreService
    retrieval_service: RetrievalService
    settings_cache: RuntimeSettingsCache
    handoff_service: HandoffService
    barge_in: BargeInEngine
    metrics_service: MetricsService
    judge_service: JudgeService
    dpo_builder: DPOBuilderService
    orchestrator: SessionOrchestrator


def build_container(settings: Settings) -> ServiceContainer:
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    emotion_analyzer = EmotionAnalyzerService(settings)
    stt_adapter = ProviderSTTAdapter(settings) if settings.provider_api_key else PassthroughSTTAdapter(settings)
    tts_service = ProviderTTSService(settings) if settings.provider_api_key else TTSSimulator(settings)
    llm_service = LLMService(settings)
    audio_storage = AudioStorageService(settings)
    vector_store = VectorStoreService(settings)
    retrieval_service = RetrievalService(settings, vector_store)
    settings_cache = RuntimeSettingsCache(settings)
    handoff_service = HandoffService(settings_cache)
    barge_in = BargeInEngine(settings)
    metrics_service = MetricsService(settings)
    judge_service = JudgeService(llm_service, metrics_service)
    dpo_builder = DPOBuilderService()
    orchestrator = SessionOrchestrator(
        llm_service,
        retrieval_service,
        tts_service,
        handoff_service,
        audio_storage,
        vector_store,
    )
    return ServiceContainer(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        emotion_analyzer=emotion_analyzer,
        stt_adapter=stt_adapter,
        tts_service=tts_service,
        llm_service=llm_service,
        audio_storage=audio_storage,
        vector_store=vector_store,
        retrieval_service=retrieval_service,
        settings_cache=settings_cache,
        handoff_service=handoff_service,
        barge_in=barge_in,
        metrics_service=metrics_service,
        judge_service=judge_service,
        dpo_builder=dpo_builder,
        orchestrator=orchestrator,
    )
