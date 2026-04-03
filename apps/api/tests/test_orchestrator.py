import asyncio

import pytest

from src.core.config import Settings
from src.models.call import CallSession
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffService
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


@pytest.mark.asyncio
async def test_orchestrator_emits_prefix_and_main_tokens():
    orchestrator = SessionOrchestrator(
        llm_service=FakeLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(Settings(handoff_base_threshold=999)),
    )
    session = CallSession()
    events: list[OutboundEvent] = []

    async def publish(event: OutboundEvent) -> None:
        events.append(event)

    class FakeAsyncSession:
        async def flush(self):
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
