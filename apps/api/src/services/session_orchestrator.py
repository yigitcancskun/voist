import asyncio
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
from src.services.tts import TTSSimulator

EventPublisher = Callable[[OutboundEvent], Awaitable[None]]
logger = logging.getLogger(__name__)


class SessionOrchestrator:
    def __init__(
        self,
        llm_service: LLMService,
        retrieval_service: RetrievalService,
        tts_service: TTSSimulator,
        handoff_service: HandoffService,
    ) -> None:
        self.llm_service = llm_service
        self.retrieval_service = retrieval_service
        self.tts_service = tts_service
        self.handoff_service = handoff_service
        self._active_main_tasks: dict[str, asyncio.Task[None]] = {}

    async def handle_transcript_final(
        self,
        db: AsyncSession,
        session: CallSession,
        transcript: str,
        stt_confidence: float | None,
        publish: EventPublisher,
    ) -> None:
        await publish(
            OutboundEvent(
                type="transcript.final",
                session_id=session.id,
                payload={"text": transcript, "role": TurnRole.USER.value, "route": "stt"},
            )
        )
        db.add(
            CallTurn(session_id=session.id, role=TurnRole.USER, content=transcript, stt_confidence=stt_confidence, route="stt")
        )
        decision = self.handoff_service.evaluate(session, stt_confidence, transcript)
        if decision.triggered:
            await self._trigger_handoff(db, session, decision.reason or "handoff", publish)
            await db.flush()
            return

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
            decision = self.handoff_service.evaluate(session, stt_confidence, transcript)
            if decision.triggered:
                await self._trigger_handoff(db, session, decision.reason or "Sistem hatasi", publish)
            else:
                raise
        finally:
            self._active_main_tasks.pop(session.id, None)
            await db.flush()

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
        db.add(CallTurn(session_id=session.id, role=TurnRole.PREFIX, content=utterance.text, route="prefix"))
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
        db.add(CallTurn(session_id=session.id, role=TurnRole.ASSISTANT, content=utterance.text, route="main"))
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
    ) -> None:
        if session.state == SessionState.HANDOFF_TRIGGERED:
            return
        session.state = SessionState.HANDOFF_TRIGGERED
        session.handoff_reason = reason
        db.add(
            CallTurn(
                session_id=session.id,
                role=TurnRole.HANDOFF,
                content="Canlı temsilciye aktarım başlatıldı.",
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
                payload={"reason": reason, "text": "Canlı temsilciye aktarım başlatıldı.", "role": TurnRole.HANDOFF.value, "route": "handoff"},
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
        if "yardim" in text:
            return "Tabii, durumu inceliyorum."
        if "kart" in text:
            return "Kart işlemini kontrol ediyorum."
        return "Talebinizi kontrol ediyorum."
