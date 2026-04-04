import asyncio
import base64
import logging
import time
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.call import CallSession, CallTurn, SystemEvent
from src.models.enums import EventType, SessionState, TurnRole
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffService
from src.services.llm import LLMService
from src.services.retrieval import RetrievalService
from src.services.audio_storage import AudioStorageService
from src.services.tts import TTSSimulator
from src.services.vector_store import VectorStoreService

EventPublisher = Callable[[OutboundEvent], Awaitable[None]]
logger = logging.getLogger(__name__)


def build_risk_payload(decision, reason: str | None = None) -> dict[str, float | str | bool]:
    return {
        "risk_score": round(decision.risk_score, 2),
        "emotion_risk": round(decision.emotion_risk, 2),
        "stt_risk": round(decision.stt_risk, 2),
        "error_risk": round(decision.error_risk, 2),
        "intent_severity": round(decision.intent_severity, 2),
        "triggered": decision.triggered,
        "reason": reason or decision.reason or "",
    }


def build_tts_payload(utterance) -> dict[str, str]:
    payload: dict[str, str] = {
        "provider": utterance.provider,
    }
    if utterance.audio_bytes:
        payload["audio_b64"] = base64.b64encode(utterance.audio_bytes).decode("ascii")
    if utterance.content_type:
        payload["content_type"] = utterance.content_type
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
        self._active_main_tasks: dict[str, asyncio.Task[None]] = {}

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
        await self.vector_store.index_turn(
            session_id=session.id,
            turn_id=user_turn.id,
            role=TurnRole.USER.value,
            route="stt",
            text=transcript,
            created_at=user_turn.created_at.isoformat() if user_turn.created_at else "",
        )
        decision = self.handoff_service.evaluate(session, stt_confidence, transcript)
        await publish(
            OutboundEvent(
                type="risk.update",
                session_id=session.id,
                payload=build_risk_payload(decision),
            )
        )
        if decision.triggered:
            await self._trigger_handoff(db, session, decision.reason or "handoff", publish, decision)
            await db.flush()
            return user_turn

        logger.info("relay.start call_id=%s", session.id)
        prefix_task = asyncio.create_task(self._run_prefix_route(db, session, transcript, publish))
        main_task = asyncio.create_task(self._run_main_route(db, session, transcript, publish))

        try:
            await asyncio.gather(prefix_task, main_task)
        except asyncio.CancelledError:
            if session.state != SessionState.HANDOFF_TRIGGERED:
                raise
        except TimeoutError:
            session.consecutive_system_errors = (session.consecutive_system_errors or 0) + 1
            decision = self.handoff_service.evaluate(session, stt_confidence, transcript)
            if decision.triggered:
                if not main_task.done():
                    main_task.cancel()
                await self._trigger_handoff(db, session, decision.reason or "LLM timeout", publish, decision)
        except Exception as exc:
            session.consecutive_system_errors = (session.consecutive_system_errors or 0) + 1
            db.add(
                SystemEvent(
                    session_id=session.id,
                    event_type=EventType.ERROR,
                    payload={"error": str(exc)},
                )
            )
            decision = self.handoff_service.evaluate(session, stt_confidence, transcript)
            if decision.triggered:
                await self._trigger_handoff(db, session, decision.reason or "System error", publish, decision)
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
    ) -> None:
        started = time.perf_counter()
        phrase = self._select_prefix_phrase(transcript)
        utterance = await self.tts_service.synthesize(phrase, route="prefix")
        latency_ms = (time.perf_counter() - started) * 1000
        session.avg_prefix_latency_ms = latency_ms
        logger.info("relay.prefix_done call_id=%s latency_ms=%.2f", session.id, latency_ms)
        prefix_turn = CallTurn(session_id=session.id, role=TurnRole.PREFIX, content=utterance.text, route="prefix")
        db.add(prefix_turn)
        await db.flush()
        await self.audio_storage.persist_wav(
            db,
            session.id,
            "prefix_tts",
            utterance.audio_bytes,
            turn_id=prefix_turn.id,
            mime_type=utterance.content_type or "audio/wav",
        )
        await self.vector_store.index_turn(
            session_id=session.id,
            turn_id=prefix_turn.id,
            role=TurnRole.PREFIX.value,
            route="prefix",
            text=utterance.text,
            created_at=prefix_turn.created_at.isoformat() if prefix_turn.created_at else "",
        )
        db.add(
            SystemEvent(
                session_id=session.id,
                event_type=EventType.LATENCY,
                payload={"route": "prefix"},
                latency_ms=latency_ms,
            )
        )
        await publish(
            OutboundEvent(
                type="prefix.response",
                session_id=session.id,
                payload={
                    "text": utterance.text,
                    "latency_ms": latency_ms,
                    "role": TurnRole.PREFIX.value,
                    "route": "prefix",
                    **build_tts_payload(utterance),
                },
            )
        )

    async def _run_main_route(
        self,
        db: AsyncSession,
        session: CallSession,
        transcript: str,
        publish: EventPublisher,
    ) -> None:
        self._active_main_tasks[session.id] = asyncio.current_task()  # type: ignore[assignment]
        started = time.perf_counter()
        context = await self.retrieval_service.fetch_context(transcript)
        buffer: list[str] = []
        first_token_ms: float | None = None
        async for token in self.llm_service.stream_response(transcript, context.to_prompt()):
            if first_token_ms is None:
                first_token_ms = (time.perf_counter() - started) * 1000
                session.avg_main_latency_ms = first_token_ms
            buffer.append(token)
            await publish(
                OutboundEvent(type="llm.token", session_id=session.id, payload={"text": token, "token": token})
            )

        response_text = "".join(buffer).strip()
        utterance = await self.tts_service.synthesize(response_text, route="main")
        total_latency_ms = (time.perf_counter() - started) * 1000
        session.total_latency_ms = total_latency_ms
        logger.info("relay.main_done call_id=%s total_latency_ms=%.2f", session.id, total_latency_ms)
        assistant_turn = CallTurn(session_id=session.id, role=TurnRole.ASSISTANT, content=utterance.text, route="main")
        db.add(assistant_turn)
        await db.flush()
        await self.audio_storage.persist_wav(
            db,
            session.id,
            "agent_tts",
            utterance.audio_bytes,
            turn_id=assistant_turn.id,
            mime_type=utterance.content_type or "audio/wav",
        )
        await self.vector_store.index_turn(
            session_id=session.id,
            turn_id=assistant_turn.id,
            role=TurnRole.ASSISTANT.value,
            route="main",
            text=utterance.text,
            created_at=assistant_turn.created_at.isoformat() if assistant_turn.created_at else "",
        )
        db.add(
            SystemEvent(
                session_id=session.id,
                event_type=EventType.TOKEN,
                payload={"route": "main", "response": response_text, "total_latency_ms": total_latency_ms},
                latency_ms=first_token_ms,
            )
        )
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
                    **build_tts_payload(utterance),
                },
            )
        )
        self._active_main_tasks.pop(session.id, None)

    async def _trigger_handoff(
        self,
        db: AsyncSession,
        session: CallSession,
        reason: str,
        publish: EventPublisher,
        decision=None,
    ) -> None:
        if session.state == SessionState.HANDOFF_TRIGGERED:
            return
        session.state = SessionState.HANDOFF_TRIGGERED
        session.handoff_reason = reason
        db.add(
            CallTurn(
                session_id=session.id,
                role=TurnRole.HANDOFF,
                content="Escalation to a live agent has started.",
                route="handoff",
            )
        )
        db.add(
            SystemEvent(session_id=session.id, event_type=EventType.HANDOFF, payload={"reason": reason})
        )
        await publish(
            OutboundEvent(
                type="handoff.triggered",
                session_id=session.id,
                payload={
                    "reason": reason,
                    "text": "Escalation to a live agent has started.",
                    "role": TurnRole.HANDOFF.value,
                    "route": "handoff",
                    **(build_risk_payload(decision, reason) if decision is not None else {}),
                },
            )
        )

    def cancel_main_route(self, session_id: str) -> None:
        task = self._active_main_tasks.get(session_id)
        if task and not task.done():
            task.cancel()

    def _select_prefix_phrase(self, transcript: str) -> str:
        text = transcript.lower()
        if "acil" in text:
            return "Hemen kontrol ediyorum."
        if "yardim" in text or "yardım" in text:
            return "Tabii, durumu inceliyorum."
        if "card" in text or "kart" in text:
            return "Kart işlemini kontrol ediyorum."
        return "Talebinizi kontrol ediyorum."
