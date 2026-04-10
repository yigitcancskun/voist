import asyncio
import base64
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.call import CallSession, CallTurn, SystemEvent
from src.models.decision import DecisionAssessment, DecisionCase
from src.models.enums import EventType, SessionState, TurnRole
from src.schemas.session import OutboundEvent
from src.services.handoff import HandoffDecision, HandoffService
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
        self._active_main_tasks: dict[str, asyncio.Task[CallTurn | None]] = {}
        self._active_response_tokens: dict[str, str] = {}
        self._playing_response_tokens: dict[str, str] = {}

    async def _persist_decision_case(
        self,
        *,
        db: AsyncSession,
        session: CallSession,
        user_turn: CallTurn | None,
        response_turn: CallTurn | None,
        decision: str,
        summary_reason: str,
        raw_payload: dict,
        risk_labels: list[str],
    ) -> None:
        assert user_turn is not None
        case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id if response_turn else None,
            source="rtc_live_session",
            topic=str(raw_payload.get("topic", "general") or "general"),
            prompt=user_turn.content,
            response=response_turn.content if response_turn else "",
            expected_response="",
            decision=decision,
            approved="pending",
            label=[],
            reviewer="",
            notes="",
            metadata_json={
                "session_state": session.state.value if hasattr(session.state, "value") else str(session.state),
                "user_turn_role": user_turn.role.value if hasattr(user_turn.role, "value") else str(user_turn.role),
                "response_turn_role": response_turn.role.value if response_turn and hasattr(response_turn.role, "value") else (str(response_turn.role) if response_turn else None),
                "stt_confidence": user_turn.stt_confidence,
                **raw_payload,
            },
        )
        db.add(case)
        await db.flush()
        db.add(
            DecisionAssessment(
                case_id=case.id,
                decision=decision,
                summary_reason=summary_reason,
                quality_risk=raw_payload.get("quality_risk"),
                policy_risk=raw_payload.get("policy_risk"),
                uncertainty_risk=raw_payload.get("uncertainty_risk"),
                risk_labels=risk_labels,
                raw_payload=raw_payload,
            )
        )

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
        preflight_decision = self.handoff_service.evaluate(transcript)
        if preflight_decision.triggered:
            await self._trigger_handoff(
                db,
                session,
                user_turn,
                preflight_decision.reason or "handoff",
                publish,
                handoff_decision=preflight_decision,
            )
            await db.flush()
            return user_turn

        playback_token = self.begin_response_cycle(session.id)
        logger.info("relay.start call_id=%s", session.id)
        main_task = asyncio.create_task(self._run_main_route(db, session, transcript, user_turn, publish, playback_token))
        assistant_turn: CallTurn | None = None

        try:
            assistant_turn = await main_task
        except asyncio.CancelledError:
            if session.state != SessionState.HANDOFF_TRIGGERED:
                raise
        except TimeoutError:
            session.consecutive_system_errors = (session.consecutive_system_errors or 0) + 1
            fallback_decision = self.handoff_service.evaluate(transcript)
            if fallback_decision.triggered:
                if not main_task.done():
                    main_task.cancel()
                await self._trigger_handoff(
                    db,
                    session,
                    user_turn,
                    fallback_decision.reason or "LLM timeout",
                    publish,
                    handoff_decision=fallback_decision,
                )
        except Exception as exc:
            session.consecutive_system_errors = (session.consecutive_system_errors or 0) + 1
            db.add(
                SystemEvent(
                    session_id=session.id,
                    event_type=EventType.ERROR,
                    payload={"error": str(exc)},
                )
            )
            fallback_decision = self.handoff_service.evaluate(transcript)
            if fallback_decision.triggered:
                await self._trigger_handoff(
                    db,
                    session,
                    user_turn,
                    fallback_decision.reason or "System error",
                    publish,
                    handoff_decision=fallback_decision,
                )
            else:
                raise
        finally:
            self._active_main_tasks.pop(session.id, None)
            await db.flush()
        if assistant_turn is not None:
            await self._persist_decision_case(
                db=db,
                session=session,
                user_turn=user_turn,
                response_turn=assistant_turn,
                decision=preflight_decision.decision,
                summary_reason=preflight_decision.summary_reason,
                risk_labels=preflight_decision.risk_labels,
                raw_payload={
                    "topic": preflight_decision.topic,
                    "route": "main",
                    "quality_risk": preflight_decision.quality_risk.level,
                    "quality_reasons": preflight_decision.quality_risk.reasons,
                    "quality_rules": preflight_decision.quality_risk.triggered_rules,
                    "policy_risk": preflight_decision.policy_risk.level,
                    "policy_reasons": preflight_decision.policy_risk.reasons,
                    "policy_rules": preflight_decision.policy_risk.triggered_rules,
                    "uncertainty_risk": preflight_decision.uncertainty_risk.level,
                    "uncertainty_reasons": preflight_decision.uncertainty_risk.reasons,
                    "uncertainty_rules": preflight_decision.uncertainty_risk.triggered_rules,
                    "triggered_rules": preflight_decision.triggered_rules,
                    "handoff_triggered": preflight_decision.triggered,
                    "handoff_reason": preflight_decision.summary_reason,
                    "toxicity_label": preflight_decision.toxicity_label,
                    "toxicity_score": preflight_decision.toxicity_score,
                },
            )
        return user_turn

    async def _run_main_route(
        self,
        db: AsyncSession,
        session: CallSession,
        transcript: str,
        user_turn: CallTurn,
        publish: EventPublisher,
        playback_token: str,
    ) -> CallTurn | None:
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
                    return None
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
        response_handoff_decision = self._evaluate_assistant_handoff_response(response_text)
        if response_handoff_decision.triggered:
            await self._trigger_handoff(
                db,
                session,
                user_turn,
                response_handoff_decision.reason or "Assistant proposed human handoff",
                publish,
                handoff_decision=response_handoff_decision,
            )
            self._active_main_tasks.pop(session.id, None)
            return None
        utterance = await self.tts_service.synthesize(response_text, route="main")
        if not self.is_token_active(session.id, playback_token):
            return None
        delivered_via_webrtc = False
        if self.rtc_service is not None and not utterance.audio_bytes:
            delivered_via_webrtc = await self.rtc_service.enqueue_utterance(
                session.id,
                playback_token,
                utterance,
                publish,
            )
        total_latency_ms = (time.perf_counter() - started) * 1000
        session.total_latency_ms = total_latency_ms
        logger.info(
            "tts.main_payload call_id=%s provider=%s delivery=%s audio_bytes=%s content_type=%s playback_token=%s",
            session.id,
            utterance.provider,
            "webrtc" if delivered_via_webrtc else ("inline" if utterance.audio_bytes else "none"),
            len(utterance.audio_bytes) if utterance.audio_bytes else 0,
            utterance.content_type,
            playback_token,
        )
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
        return assistant_turn

    def _evaluate_assistant_handoff_response(self, response_text: str) -> HandoffDecision:
        decision = self.handoff_service.evaluate(response_text)
        if not decision.triggered:
            return decision
        if decision.summary_reason == "Customer requested human escalation.":
            return replace(
                decision,
                summary_reason="Assistant response proposed human handoff.",
            )
        return decision

    async def _trigger_handoff(
        self,
        db: AsyncSession,
        session: CallSession,
        user_turn: CallTurn | None,
        reason: str,
        publish: EventPublisher,
        handoff_decision: HandoffDecision | None = None,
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
        if self.rtc_service is not None and not utterance.audio_bytes:
            delivered_via_webrtc = await self.rtc_service.enqueue_utterance(
                session.id,
                playback_token,
                utterance,
                publish,
            )
        logger.info(
            "tts.handoff_payload call_id=%s provider=%s delivery=%s audio_bytes=%s content_type=%s playback_token=%s",
            session.id,
            utterance.provider,
            "webrtc" if delivered_via_webrtc else ("inline" if utterance.audio_bytes else "none"),
            len(utterance.audio_bytes) if utterance.audio_bytes else 0,
            utterance.content_type,
            playback_token,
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
                    "decision": handoff_decision.decision if handoff_decision else "handoff",
                    "topic": handoff_decision.topic if handoff_decision else "general",
                    "summary_reason": handoff_decision.summary_reason if handoff_decision else reason,
                    "risk_labels": handoff_decision.risk_labels if handoff_decision else risk_labels,
                    "triggered_rules": handoff_decision.triggered_rules if handoff_decision else risk_labels,
                    "quality_risk": handoff_decision.quality_risk.level if handoff_decision else "unknown",
                    "policy_risk": handoff_decision.policy_risk.level if handoff_decision else "unknown",
                    "uncertainty_risk": handoff_decision.uncertainty_risk.level if handoff_decision else "unknown",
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
            SystemEvent(
                session_id=session.id,
                event_type=EventType.HANDOFF,
                payload={
                    "reason": reason,
                    **(handoff_decision.to_payload() if handoff_decision else {}),
                },
            )
        )
        risk_labels = list(handoff_decision.risk_labels) if handoff_decision else []
        if handoff_decision is not None and handoff_decision.toxicity_label == "toxic" and "toxicity_risk" not in risk_labels:
            risk_labels.append("toxicity_risk")
        if handoff_decision is not None and handoff_decision.summary_reason == "Customer requested human escalation." and "escalation_request" not in risk_labels:
            risk_labels.append("escalation_request")
        if not risk_labels:
            risk_labels.append("handoff")
        if user_turn is not None:
            await self._persist_decision_case(
                db=db,
                session=session,
                user_turn=user_turn,
                response_turn=handoff_turn,
                decision="handoff",
                summary_reason=handoff_decision.summary_reason if handoff_decision else reason,
                risk_labels=risk_labels,
                raw_payload={
                    "topic": handoff_decision.topic if handoff_decision else "general",
                    "route": "handoff",
                    "quality_risk": handoff_decision.quality_risk.level if handoff_decision else "unknown",
                    "quality_reasons": handoff_decision.quality_risk.reasons if handoff_decision else [],
                    "quality_rules": handoff_decision.quality_risk.triggered_rules if handoff_decision else [],
                    "policy_risk": handoff_decision.policy_risk.level if handoff_decision else "unknown",
                    "policy_reasons": handoff_decision.policy_risk.reasons if handoff_decision else [],
                    "policy_rules": handoff_decision.policy_risk.triggered_rules if handoff_decision else [],
                    "uncertainty_risk": handoff_decision.uncertainty_risk.level if handoff_decision else "unknown",
                    "uncertainty_reasons": handoff_decision.uncertainty_risk.reasons if handoff_decision else [],
                    "uncertainty_rules": handoff_decision.uncertainty_risk.triggered_rules if handoff_decision else [],
                    "triggered_rules": handoff_decision.triggered_rules if handoff_decision else risk_labels,
                    "handoff_reason": reason,
                    "toxicity_label": getattr(handoff_decision, "toxicity_label", None),
                    "toxicity_score": getattr(handoff_decision, "toxicity_score", None),
                },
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

    def _build_handoff_text(self, reason: str) -> str:
        lowered = reason.lower()
        if "customer requested human escalation" in lowered:
            return "Tamam, sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."
        if "verbal escalation" in lowered or "high emotion" in lowered:
            return "Sakin ilerleyebilmek için sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."
        return "Tamam, sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."
