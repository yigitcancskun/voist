import asyncio
from datetime import datetime, UTC

import pytest

from src.core.config import Settings
from src.models.call import CallSession
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffService
from src.services.runtime_settings import HandoffSettingsSnapshot, RuntimeSettingsCache
from src.services.session_orchestrator import SessionOrchestrator
from src.services.tts import TTSSimulator


class FakeRetrievalService:
    async def fetch_context(self, transcript: str):
        return type("Ctx", (), {"to_prompt": lambda self: "context"})()


class FakeLLMService:
    async def stream_response(self, transcript: str, context: str):
        for token in ["Merhaba", " ", "yardim", " ", "ediyorum."]:
            await asyncio.sleep(0)
            yield token

    def fallback_response(self, transcript: str) -> str:
        return "Talebinizi aldım. Hemen kontrol ediyorum."


class FailingLLMService:
    async def stream_response(self, transcript: str, context: str):
        raise RuntimeError("upstream failed")
        yield  # pragma: no cover

    def fallback_response(self, transcript: str) -> str:
        return "Talebinizi aldım. Hemen kontrol ediyorum."


class FakeAudioStorage:
    async def persist_wav(self, *args, **kwargs):
        return None


class FakeVectorStore:
    async def index_turn(self, *args, **kwargs):
        return None


@pytest.mark.asyncio
async def test_orchestrator_emits_prefix_and_main_tokens():
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=999,
        max_sequential_errors=99,
    ))
    orchestrator = SessionOrchestrator(
        llm_service=FakeLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(cache),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    session = CallSession(id="test-session", latest_emotion_delta=0, consecutive_system_errors=0, low_confidence_stt_count=0)
    events: list[OutboundEvent] = []

    async def publish(event: OutboundEvent) -> None:
        events.append(event)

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

    await orchestrator.handle_transcript_final(
        db=FakeAsyncSession(),
        session=session,
        transcript="yardim eder misin",
        stt_confidence=0.99,
        publish=publish,
    )

    assert any(event.type == "prefix.response" for event in events)
    assert any(event.type == "llm.token" for event in events)


@pytest.mark.asyncio
async def test_orchestrator_returns_main_response_when_llm_stream_fails():
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=999,
        max_sequential_errors=99,
    ))
    orchestrator = SessionOrchestrator(
        llm_service=FailingLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(cache),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    session = CallSession(id="test-session", latest_emotion_delta=0, consecutive_system_errors=0, low_confidence_stt_count=0)
    events: list[OutboundEvent] = []

    async def publish(event: OutboundEvent) -> None:
        events.append(event)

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

    await orchestrator.handle_transcript_final(
        db=FakeAsyncSession(),
        session=session,
        transcript="yardim eder misin",
        stt_confidence=0.99,
        publish=publish,
    )

    main_events = [event for event in events if event.type == "main.response"]
    assert len(main_events) == 1
    assert main_events[0].payload["text"] == "Talebinizi aldım. Hemen kontrol ediyorum."
