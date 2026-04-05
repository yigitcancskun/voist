import asyncio
from datetime import UTC, datetime

import pytest

from src.core.config import Settings
from src.models.call import CallSession
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffService
from src.services.runtime_settings import HandoffSettingsSnapshot, RuntimeSettingsCache
from src.services.session_orchestrator import SessionOrchestrator
from src.services.tts import TTSSimulator


class SlowLLMService:
    async def stream_response(self, transcript: str, context: str):
        yield "Merhaba"
        await asyncio.sleep(0.05)
        yield " dunya"

    def fallback_response(self, transcript: str) -> str:
        return "Fallback"


class FakeRetrievalService:
    async def fetch_context(self, transcript: str):
        return type("Ctx", (), {"to_prompt": lambda self: "context"})()


class FakeAudioStorage:
    async def persist_wav(self, *args, **kwargs):
        return None


class FakeVectorStore:
    async def index_turn(self, *args, **kwargs):
        return None


class FakeAsyncSession:
    def __init__(self):
        self.values = []
        self.next_id = 1

    def add(self, value):
        self.values.append(value)
        return None

    async def flush(self):
        for value in self.values:
            if getattr(value, "id", None) is None:
                value.id = self.next_id
                self.next_id += 1
            if getattr(value, "created_at", None) is None:
                value.created_at = datetime.now(UTC)
        return None


@pytest.mark.asyncio
async def test_main_response_is_dropped_after_interrupt():
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=999,
        max_sequential_errors=99,
    ))
    orchestrator = SessionOrchestrator(
        llm_service=SlowLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(cache),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    events: list[OutboundEvent] = []

    async def publish(event: OutboundEvent):
        events.append(event)

    session = CallSession(id="interrupt-session", latest_emotion_delta=0, consecutive_system_errors=0, low_confidence_stt_count=0)
    token = orchestrator.begin_response_cycle(session.id)
    task = asyncio.create_task(
        orchestrator._run_main_route(
            FakeAsyncSession(),
            session,
            "yardim",
            publish,
            token,
        )
    )
    await asyncio.sleep(0.01)
    interrupted = orchestrator.interrupt_response(session.id)
    with pytest.raises(asyncio.CancelledError):
        await task

    assert interrupted == token
    assert all(event.type != "main.response" for event in events)
