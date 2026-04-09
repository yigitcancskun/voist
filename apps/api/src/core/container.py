from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from src.core.config import Settings
from src.db.session import create_engine, create_session_factory
from src.services.audio_storage import AudioStorageService
from src.services.barge_in import BargeInEngine
from src.services.handoff import HandoffService
from src.services.llm import LLMService
from src.services.live_session import LiveSessionService
from src.services.retrieval import RetrievalService
from src.services.rtc import RTCService
from src.services.session_orchestrator import SessionOrchestrator
from src.services.speech_segmenter import SpeechSegmenter, build_vad_service
from src.services.stt import ProviderSTTAdapter, PassthroughSTTAdapter
from src.services.tts import ProviderTTSService, TTSSimulator
from src.services.vector_store import VectorStoreService


@dataclass(slots=True)
class ServiceContainer:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker
    stt_adapter: PassthroughSTTAdapter | ProviderSTTAdapter
    tts_service: TTSSimulator | ProviderTTSService
    llm_service: LLMService
    audio_storage: AudioStorageService
    vector_store: VectorStoreService
    retrieval_service: RetrievalService
    handoff_service: HandoffService
    barge_in: BargeInEngine
    speech_segmenter: SpeechSegmenter
    orchestrator: SessionOrchestrator
    live_session: LiveSessionService
    rtc_service: RTCService


def build_container(settings: Settings) -> ServiceContainer:
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    stt_adapter = ProviderSTTAdapter(settings) if settings.provider_api_key else PassthroughSTTAdapter(settings)
    tts_service = ProviderTTSService(settings) if settings.provider_api_key else TTSSimulator(settings)
    llm_service = LLMService(settings)
    audio_storage = AudioStorageService(settings)
    vector_store = VectorStoreService(settings)
    retrieval_service = RetrievalService(settings, vector_store)
    handoff_service = HandoffService(settings)
    vad_service = build_vad_service(settings)
    barge_in = BargeInEngine(settings, vad_service=vad_service)
    speech_segmenter = SpeechSegmenter(settings, vad_service=vad_service)
    orchestrator = SessionOrchestrator(
        llm_service,
        retrieval_service,
        tts_service,
        handoff_service,
        audio_storage,
        vector_store,
    )
    container = ServiceContainer(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        stt_adapter=stt_adapter,
        tts_service=tts_service,
        llm_service=llm_service,
        audio_storage=audio_storage,
        vector_store=vector_store,
        retrieval_service=retrieval_service,
        handoff_service=handoff_service,
        barge_in=barge_in,
        speech_segmenter=speech_segmenter,
        orchestrator=orchestrator,
        live_session=None,  # type: ignore[arg-type]
        rtc_service=None,  # type: ignore[arg-type]
    )
    container.live_session = LiveSessionService(container)
    container.rtc_service = RTCService(container)
    container.orchestrator.rtc_service = container.rtc_service
    return container
