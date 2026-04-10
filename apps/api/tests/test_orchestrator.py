import asyncio
from datetime import datetime, UTC

import pytest

from src.models.call import CallSession
from src.models.decision import DecisionAssessment, DecisionCase
from src.core.config import Settings
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffService
from src.services.session_orchestrator import SessionOrchestrator
from src.services.tts import SynthesizedUtterance, TTSSimulator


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


class EscalatingLLMService:
    async def stream_response(self, transcript: str, context: str):
        for token in ["Anladım, ", "sizi ", "hemen ", "ilgili ", "insan ", "temsilcisine ", "aktarıyorum."]:
            await asyncio.sleep(0)
            yield token

    def fallback_response(self, transcript: str) -> str:
        return "Anladım, sizi hemen ilgili insan temsilcisine aktarıyorum."


class FakeAudioStorage:
    async def persist_wav(self, *args, **kwargs):
        return None


class FakeVectorStore:
    async def index_turn(self, *args, **kwargs):
        return None


class FakeToxicityClassifier:
    def classify(self, text: str):
        return None


class FakeRTCService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    async def enqueue_utterance(self, session_id: str, playback_token: str, utterance, publish) -> bool:
        self.calls.append((session_id, playback_token, utterance.route))
        return True


class FakeAudioTTSService:
    def __init__(self, route_to_audio: dict[str, bytes] | None = None) -> None:
        self.route_to_audio = route_to_audio or {
            "main": b"fake-main-audio",
            "handoff": b"fake-handoff-audio",
        }

    async def synthesize(self, text: str, route: str) -> SynthesizedUtterance:
        return SynthesizedUtterance(
            text=text,
            route=route,
            audio_bytes=self.route_to_audio.get(route),
            content_type="audio/wav",
            provider="fake-tts",
        )


@pytest.mark.asyncio
async def test_orchestrator_emits_main_tokens():
    orchestrator = SessionOrchestrator(
        llm_service=FakeLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(Settings(), toxicity_classifier=FakeToxicityClassifier()),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    session = CallSession(id="test-session", consecutive_system_errors=0, low_confidence_stt_count=0)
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

    db = FakeAsyncSession()
    await orchestrator.handle_transcript_final(
        db=db,
        session=session,
        transcript="yardim eder misin",
        stt_confidence=0.99,
        publish=publish,
    )

    assert any(event.type == "llm.token" for event in events)
    assert any(event.type == "main.response" for event in events)
    decision_cases = [value for value in db.values if isinstance(value, DecisionCase)]
    assessments = [value for value in db.values if isinstance(value, DecisionAssessment)]
    assert len(decision_cases) == 1
    assert decision_cases[0].decision == "respond"
    assert decision_cases[0].prompt == "yardim eder misin"
    assert decision_cases[0].response == "Merhaba yardim ediyorum."
    assert len(assessments) == 1
    assert assessments[0].decision == "respond"
    assert assessments[0].quality_risk in {"low", "medium"}
    assert assessments[0].policy_risk == "low"
    assert assessments[0].uncertainty_risk in {"low", "medium"}


@pytest.mark.asyncio
async def test_orchestrator_returns_main_response_when_llm_stream_fails():
    orchestrator = SessionOrchestrator(
        llm_service=FailingLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(Settings(), toxicity_classifier=FakeToxicityClassifier()),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    session = CallSession(id="test-session", consecutive_system_errors=0, low_confidence_stt_count=0)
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

    db = FakeAsyncSession()
    await orchestrator.handle_transcript_final(
        db=db,
        session=session,
        transcript="yardim eder misin",
        stt_confidence=0.99,
        publish=publish,
    )

    main_events = [event for event in events if event.type == "main.response"]
    assert len(main_events) == 1
    assert main_events[0].payload["text"] == "Talebinizi aldım. Hemen kontrol ediyorum."
    decision_cases = [value for value in db.values if isinstance(value, DecisionCase)]
    assert len(decision_cases) == 1
    assert decision_cases[0].response == "Talebinizi aldım. Hemen kontrol ediyorum."
    assessments = [value for value in db.values if isinstance(value, DecisionAssessment)]
    assert len(assessments) == 1
    assert assessments[0].decision == "respond"


@pytest.mark.asyncio
async def test_orchestrator_persists_handoff_case_for_direct_escalation():
    orchestrator = SessionOrchestrator(
        llm_service=FakeLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(Settings(), toxicity_classifier=FakeToxicityClassifier()),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    session = CallSession(id="test-session", consecutive_system_errors=0, low_confidence_stt_count=0)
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

    db = FakeAsyncSession()
    await orchestrator.handle_transcript_final(
        db=db,
        session=session,
        transcript="Beni hemen müşteri temsilcisine bağla",
        stt_confidence=0.88,
        publish=publish,
    )

    decision_cases = [value for value in db.values if isinstance(value, DecisionCase)]
    assessments = [value for value in db.values if isinstance(value, DecisionAssessment)]
    assert len(decision_cases) == 1
    assert decision_cases[0].decision == "handoff"
    assert decision_cases[0].response.startswith("Tamam, sizi canlı temsilciye aktarıyorum")
    assert len(assessments) == 1
    assert assessments[0].decision == "handoff"
    assert assessments[0].policy_risk == "high"
    assert "escalation_request" in assessments[0].risk_labels
    assert any(event.type == "handoff.triggered" for event in events)


@pytest.mark.asyncio
async def test_orchestrator_converts_llm_handoff_phrase_into_system_handoff():
    orchestrator = SessionOrchestrator(
        llm_service=EscalatingLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=TTSSimulator(),
        handoff_service=HandoffService(Settings(), toxicity_classifier=FakeToxicityClassifier()),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    session = CallSession(id="test-session", consecutive_system_errors=0, low_confidence_stt_count=0)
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

    db = FakeAsyncSession()
    await orchestrator.handle_transcript_final(
        db=db,
        session=session,
        transcript="hayir ben emememis hizmetlerine bagli",
        stt_confidence=0.42,
        publish=publish,
    )

    assert any(event.type == "handoff.triggered" for event in events)
    assert all(event.type != "main.response" for event in events)
    decision_cases = [value for value in db.values if isinstance(value, DecisionCase)]
    assessments = [value for value in db.values if isinstance(value, DecisionAssessment)]
    assert len(decision_cases) == 1
    assert decision_cases[0].decision == "handoff"
    assert decision_cases[0].response.startswith("Tamam, sizi canlı temsilciye aktarıyorum")


@pytest.mark.asyncio
async def test_orchestrator_prefers_webrtc_delivery_for_main_response_when_audio_exists():
    orchestrator = SessionOrchestrator(
        llm_service=FakeLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=FakeAudioTTSService(),
        handoff_service=HandoffService(Settings(), toxicity_classifier=FakeToxicityClassifier()),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    orchestrator.rtc_service = FakeRTCService()
    session = CallSession(id="test-session", consecutive_system_errors=0, low_confidence_stt_count=0)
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

    db = FakeAsyncSession()
    await orchestrator.handle_transcript_final(
        db=db,
        session=session,
        transcript="yardim eder misin",
        stt_confidence=0.99,
        publish=publish,
    )

    main_events = [event for event in events if event.type == "main.response"]
    assert len(main_events) == 1
    assert main_events[0].payload["delivery"] == "webrtc"
    assert len(orchestrator.rtc_service.calls) == 1
    assert orchestrator.rtc_service.calls[0][0] == session.id
    assert orchestrator.rtc_service.calls[0][2] == "main"


@pytest.mark.asyncio
async def test_orchestrator_prefers_webrtc_delivery_for_handoff_when_audio_exists():
    orchestrator = SessionOrchestrator(
        llm_service=FakeLLMService(),
        retrieval_service=FakeRetrievalService(),
        tts_service=FakeAudioTTSService(),
        handoff_service=HandoffService(Settings(), toxicity_classifier=FakeToxicityClassifier()),
        audio_storage=FakeAudioStorage(),
        vector_store=FakeVectorStore(),
    )
    orchestrator.rtc_service = FakeRTCService()
    session = CallSession(id="test-session", consecutive_system_errors=0, low_confidence_stt_count=0)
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

    db = FakeAsyncSession()
    await orchestrator.handle_transcript_final(
        db=db,
        session=session,
        transcript="Beni hemen müşteri temsilcisine bağla",
        stt_confidence=0.88,
        publish=publish,
    )

    handoff_events = [event for event in events if event.type == "handoff.triggered"]
    assert len(handoff_events) == 1
    assert handoff_events[0].payload["delivery"] == "webrtc"
    assert len(orchestrator.rtc_service.calls) == 1
    assert orchestrator.rtc_service.calls[0][0] == session.id
    assert orchestrator.rtc_service.calls[0][2] == "handoff"
