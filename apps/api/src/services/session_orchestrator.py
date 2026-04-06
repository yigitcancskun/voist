import asyncio
import base64
import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.call import CallSession, CallTurn, SystemEvent
from src.models.enums import EventType, SessionState, TurnRole
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffService
from src.services.llm import LLMService
from src.services.retrieval import RetrievalService
from src.services.audio_storage import AudioStorageService
from src.services.tts import TTSSimulator
from src.services.turkish_text import sanitize_voice_text
from src.services.vector_store import VectorStoreService

EventPublisher = Callable[[OutboundEvent], Awaitable[None]]
logger = logging.getLogger(__name__)
RETRIEVAL_BUDGET_SECONDS = 0.45

def build_tts_payload(utterance) -> dict[str, str]:
    payload: dict[str, str] = {
        "provider": utterance.provider,
        "delivery": "inline",
    }
    if utterance.audio_bytes:
        payload["audio_b64"] = base64.b64encode(utterance.audio_bytes).decode("ascii")
    if utterance.content_type:
        payload["content_type"] = utterance.content_type
    return payload


def _serialize_tts_payload(utterance, delivered_via_webrtc: bool) -> dict[str, str]:
    payload = build_tts_payload(utterance)
    if delivered_via_webrtc:
        payload["delivery"] = "webrtc"
    elif not utterance.audio_bytes:
        payload["delivery"] = "none"
    return payload


class SessionOrchestrator:
    def __init__(
        self,
        llm_service: LLMService,
        retrieval_service: RetrievalService,
        tts_service: TTSSimulator,
        handoff_service: HandoffService,
        audio_storage: AudioStorageService,
        vector_store: VectorStoreService,
    ) -> None:
        self.llm_service = llm_service
        self.retrieval_service = retrieval_service
        self.tts_service = tts_service
        self.handoff_service = handoff_service
        self.audio_storage = audio_storage
        self.vector_store = vector_store
        self.rtc_service = None
        self._active_main_tasks: dict[str, asyncio.Task[None]] = {}
        self._active_response_tokens: dict[str, str] = {}
        self._playing_response_tokens: dict[str, str] = {}

    async def _index_turn_safe(
        self,
        *,
        session_id: str,
        turn_id: int,
        role: str,
        route: str | None,
        text: str,
        created_at: str,
    ) -> None:
        try:
            await self.vector_store.index_turn(
                session_id=session_id,
                turn_id=turn_id,
                role=role,
                route=route,
                text=text,
                created_at=created_at,
            )
        except Exception:
            logger.exception("vector_store.index_turn_failed session_id=%s turn_id=%s", session_id, turn_id)

    async def handle_transcript_final(
        self,
        db: AsyncSession,
        session: CallSession,
        transcript: str,
        stt_confidence: float | None,
        publish: EventPublisher,
    ) -> CallTurn:
        await publish(
            OutboundEvent(
                type="transcript.final",
                session_id=session.id,
                payload={"text": transcript, "role": TurnRole.USER.value, "route": "stt"},
            )
        )
        user_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.USER,
            content=transcript,
            stt_confidence=stt_confidence,
            route="stt",
        )
        db.add(user_turn)
        await db.flush()
        asyncio.create_task(self._index_turn_safe(
            session_id=session.id,
            turn_id=user_turn.id,
            role=TurnRole.USER.value,
            route="stt",
            text=transcript,
            created_at=user_turn.created_at.isoformat() if user_turn.created_at else "",
        ))
        decision = self.handoff_service.evaluate(transcript)
        if decision.triggered:
            await self._trigger_handoff(db, session, decision.reason or "handoff", publish)
            await db.flush()
            return user_turn

        playback_token = self.begin_response_cycle(session.id)
        logger.info("relay.start call_id=%s", session.id)
        prefix_task = asyncio.create_task(self._run_prefix_route(db, session, transcript, publish, playback_token))
        main_task = asyncio.create_task(self._run_main_route(db, session, transcript, publish, playback_token))

        try:
            await asyncio.gather(prefix_task, main_task)
        except asyncio.CancelledError:
            if session.state != SessionState.HANDOFF_TRIGGERED:
                raise
        except TimeoutError:
            session.consecutive_system_errors = (session.consecutive_system_errors or 0) + 1
            decision = self.handoff_service.evaluate(transcript)
            if decision.triggered:
                if not main_task.done():
                    main_task.cancel()
                await self._trigger_handoff(db, session, decision.reason or "LLM timeout", publish)
        except Exception as exc:
            session.consecutive_system_errors = (session.consecutive_system_errors or 0) + 1
            db.add(
                SystemEvent(
                    session_id=session.id,
                    event_type=EventType.ERROR,
                    payload={"error": str(exc)},
                )
            )
            decision = self.handoff_service.evaluate(transcript)
            if decision.triggered:
                await self._trigger_handoff(db, session, decision.reason or "System error", publish)
            else:
                raise
        finally:
            self._active_main_tasks.pop(session.id, None)
            await db.flush()
        return user_turn

    async def _run_prefix_route(
        self,
        db: AsyncSession,
        session: CallSession,
        transcript: str,
        publish: EventPublisher,
        playback_token: str,
    ) -> None:
        started = time.perf_counter()
        phrase = self._select_prefix_phrase(transcript)
        phrase = sanitize_voice_text(phrase)
        utterance = await self.tts_service.synthesize(phrase, route="prefix")
        if not self.is_token_active(session.id, playback_token):
            return
        delivered_via_webrtc = False
        if self.rtc_service is not None:
            delivered_via_webrtc = await self.rtc_service.enqueue_utterance(
                session.id,
                playback_token,
                utterance,
                publish,
            )
        latency_ms = (time.perf_counter() - started) * 1000
        session.avg_prefix_latency_ms = latency_ms
        logger.info("relay.prefix_done call_id=%s latency_ms=%.2f", session.id, latency_ms)
        prefix_turn = CallTurn(session_id=session.id, role=TurnRole.PREFIX, content=utterance.text, route="prefix")
        db.add(prefix_turn)
        await db.flush()
        await publish(
            OutboundEvent(
                type="prefix.response",
                session_id=session.id,
                payload={
                    "text": utterance.text,
                    "latency_ms": latency_ms,
                    "role": TurnRole.PREFIX.value,
                    "route": "prefix",
                    "playback_token": playback_token,
                    **_serialize_tts_payload(utterance, delivered_via_webrtc),
                },
            )
        )
        try:
            await self.audio_storage.persist_wav(
                db,
                session.id,
                "prefix_tts",
                utterance.audio_bytes,
                turn_id=prefix_turn.id,
                mime_type=utterance.content_type or "audio/wav",
            )
        except Exception:
            logger.exception("audio_storage.prefix_failed call_id=%s", session.id)
        asyncio.create_task(self._index_turn_safe(
            session_id=session.id,
            turn_id=prefix_turn.id,
            role=TurnRole.PREFIX.value,
            route="prefix",
            text=utterance.text,
            created_at=prefix_turn.created_at.isoformat() if prefix_turn.created_at else "",
        ))
        db.add(
            SystemEvent(
                session_id=session.id,
                event_type=EventType.LATENCY,
                payload={"route": "prefix"},
                latency_ms=latency_ms,
            )
        )

    async def _run_main_route(
        self,
        db: AsyncSession,
        session: CallSession,
        transcript: str,
        publish: EventPublisher,
        playback_token: str,
    ) -> None:
        self._active_main_tasks[session.id] = asyncio.current_task()  # type: ignore[assignment]
        started = time.perf_counter()
        try:
            async with asyncio.timeout(RETRIEVAL_BUDGET_SECONDS):
                context = await self.retrieval_service.fetch_context(transcript)
        except TimeoutError:
            logger.warning("retrieval.fetch_context_timeout call_id=%s budget_s=%.2f", session.id, RETRIEVAL_BUDGET_SECONDS)
            context = type("FallbackRetrievalContext", (), {"to_prompt": lambda self: "Ek baglam yok."})()
        except Exception:
            logger.exception("retrieval.fetch_context_failed call_id=%s", session.id)
            context = type("FallbackRetrievalContext", (), {"to_prompt": lambda self: "Ek baglam yok."})()
        buffer: list[str] = []
        first_token_ms: float | None = None
        try:
            async for token in self.llm_service.stream_response(transcript, context.to_prompt()):
                if not self.is_token_active(session.id, playback_token):
                    return
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - started) * 1000
                    session.avg_main_latency_ms = first_token_ms
                buffer.append(token)
                await publish(
                    OutboundEvent(
                        type="llm.token",
                        session_id=session.id,
                        payload={"text": token, "token": token, "playback_token": playback_token},
                    )
                )
        except Exception:
            logger.exception("llm.stream_response_failed call_id=%s", session.id)

        response_text = "".join(buffer).strip()
        if not response_text:
            response_text = self.llm_service.fallback_response(transcript)
            if first_token_ms is None:
                first_token_ms = (time.perf_counter() - started) * 1000
                session.avg_main_latency_ms = first_token_ms
        response_text = sanitize_voice_text(response_text)
        utterance = await self.tts_service.synthesize(response_text, route="main")
        if not self.is_token_active(session.id, playback_token):
            return
        delivered_via_webrtc = False
        if self.rtc_service is not None:
            delivered_via_webrtc = await self.rtc_service.enqueue_utterance(
                session.id,
                playback_token,
                utterance,
                publish,
            )
        total_latency_ms = (time.perf_counter() - started) * 1000
        session.total_latency_ms = total_latency_ms
        logger.info("relay.main_done call_id=%s total_latency_ms=%.2f", session.id, total_latency_ms)
        assistant_turn = CallTurn(session_id=session.id, role=TurnRole.ASSISTANT, content=utterance.text, route="main")
        db.add(assistant_turn)
        await db.flush()
        await publish(
            OutboundEvent(
                type="main.response",
                session_id=session.id,
                payload={
                    "text": utterance.text,
                    "latency_ms": first_token_ms,
                    "total_latency_ms": total_latency_ms,
                    "role": TurnRole.ASSISTANT.value,
                    "route": "main",
                    "playback_token": playback_token,
                    **_serialize_tts_payload(utterance, delivered_via_webrtc),
                },
            )
        )
        try:
            await self.audio_storage.persist_wav(
                db,
                session.id,
                "agent_tts",
                utterance.audio_bytes,
                turn_id=assistant_turn.id,
                mime_type=utterance.content_type or "audio/wav",
            )
        except Exception:
            logger.exception("audio_storage.main_failed call_id=%s", session.id)
        asyncio.create_task(self._index_turn_safe(
            session_id=session.id,
            turn_id=assistant_turn.id,
            role=TurnRole.ASSISTANT.value,
            route="main",
            text=utterance.text,
            created_at=assistant_turn.created_at.isoformat() if assistant_turn.created_at else "",
        ))
        db.add(
            SystemEvent(
                session_id=session.id,
                event_type=EventType.TOKEN,
                payload={"route": "main", "response": response_text, "total_latency_ms": total_latency_ms},
                latency_ms=first_token_ms,
            )
        )
        self._active_main_tasks.pop(session.id, None)

    async def _trigger_handoff(
        self,
        db: AsyncSession,
        session: CallSession,
        reason: str,
        publish: EventPublisher,
    ) -> None:
        if session.state == SessionState.HANDOFF_TRIGGERED:
            return
        playback_token = self.begin_response_cycle(session.id)
        session.state = SessionState.HANDOFF_TRIGGERED
        session.handoff_reason = reason
        handoff_text = sanitize_voice_text(self._build_handoff_text(reason))
        utterance = await self.tts_service.synthesize(handoff_text, route="handoff")
        if not self.is_token_active(session.id, playback_token):
            return
        delivered_via_webrtc = False
        if self.rtc_service is not None:
            delivered_via_webrtc = await self.rtc_service.enqueue_utterance(
                session.id,
                playback_token,
                utterance,
                publish,
            )
        handoff_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.HANDOFF,
            content=utterance.text,
            route="handoff",
        )
        db.add(
            handoff_turn
        )
        await db.flush()
        await publish(
            OutboundEvent(
                type="handoff.triggered",
                session_id=session.id,
                payload={
                    "reason": reason,
                    "text": utterance.text,
                    "role": TurnRole.HANDOFF.value,
                    "route": "handoff",
                    "playback_token": playback_token,
                    **_serialize_tts_payload(utterance, delivered_via_webrtc),
                },
            )
        )
        try:
            await self.audio_storage.persist_wav(
                db,
                session.id,
                "handoff_tts",
                utterance.audio_bytes,
                turn_id=handoff_turn.id,
                mime_type=utterance.content_type or "audio/wav",
            )
        except Exception:
            logger.exception("audio_storage.handoff_failed call_id=%s", session.id)
        db.add(
            SystemEvent(session_id=session.id, event_type=EventType.HANDOFF, payload={"reason": reason})
        )

    def cancel_main_route(self, session_id: str) -> None:
        task = self._active_main_tasks.get(session_id)
        if task and not task.done():
            task.cancel()

    def begin_response_cycle(self, session_id: str) -> str:
        playback_token = uuid4().hex
        self._active_response_tokens[session_id] = playback_token
        return playback_token

    def is_token_active(self, session_id: str, playback_token: str) -> bool:
        return self._active_response_tokens.get(session_id) == playback_token

    def mark_playback_started(self, session_id: str, playback_token: str) -> None:
        if self.is_token_active(session_id, playback_token):
            self._playing_response_tokens[session_id] = playback_token

    def mark_playback_finished(self, session_id: str, playback_token: str) -> None:
        if self._playing_response_tokens.get(session_id) == playback_token:
            self._playing_response_tokens.pop(session_id, None)

    def is_agent_speaking(self, session_id: str) -> bool:
        return session_id in self._playing_response_tokens

    def interrupt_response(self, session_id: str) -> str | None:
        token = self._active_response_tokens.pop(session_id, None)
        self._playing_response_tokens.pop(session_id, None)
        self.cancel_main_route(session_id)
        return token

    def _select_prefix_phrase(self, transcript: str) -> str:
        text = transcript.lower()
        if "acil" in text:
            return "Hemen kontrol ediyorum."
        if "yardim" in text or "yardım" in text:
            return "Tabii, durumu inceliyorum."
        if "card" in text or "kart" in text:
            return "Kart işlemini kontrol ediyorum."
        return "Talebinizi kontrol ediyorum."

    def _build_handoff_text(self, reason: str) -> str:
        lowered = reason.lower()
        if "customer requested human escalation" in lowered:
            return "Tamam, sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."
        if "verbal escalation" in lowered or "high emotion" in lowered:
            return "Sakin ilerleyebilmek için sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."
        return "Tamam, sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."
