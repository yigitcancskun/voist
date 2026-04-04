import asyncio
import base64
import logging
from datetime import datetime
from weakref import WeakSet

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from src.core.container import ServiceContainer
from src.models.call import CallSession, EmotionSample
from src.models.enums import EventType, SessionState
from src.schemas.session import (
    AudioChunkEvent,
    OutboundEvent,
    SessionEndEvent,
    SessionStartEvent,
    TranscriptFinalEvent,
    TranscriptPartialEvent,
)

router = APIRouter()
logger = logging.getLogger(__name__)
active_sockets: WeakSet[WebSocket] = WeakSet()
audio_buffers: dict[str, bytearray] = {}


@router.websocket("/ws/live-session")
async def live_session_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    active_sockets.add(websocket)
    container: ServiceContainer = websocket.app.state.container
    active_session_id: str | None = None

    async def publish(event: OutboundEvent) -> None:
        dead_sockets: list[WebSocket] = []
        for socket in list(active_sockets):
            try:
                await socket.send_json(event.model_dump(mode="json"))
            except Exception:
                dead_sockets.append(socket)
        for socket in dead_sockets:
            active_sockets.discard(socket)

    async with container.session_factory() as db:
        try:
            while True:
                message = await websocket.receive_json()
                message_type = message.get("event")

                if message_type == "session.start":
                    payload = SessionStartEvent.model_validate(message)
                    session = await db.get(CallSession, payload.metadata.call_id)
                    if session is None:
                        session = CallSession(id=payload.metadata.call_id)
                        db.add(session)
                        await db.flush()
                    active_session_id = session.id
                    audio_buffers[session.id] = bytearray()
                    logger.info("session.start call_id=%s", session.id)
                    await publish(
                        OutboundEvent(
                            type="session.state",
                            session_id=session.id,
                            payload={"state": session.state},
                        )
                    )
                    await db.commit()

                elif message_type == "audio.chunk" and active_session_id:
                    payload = AudioChunkEvent.model_validate(message)
                    session = await db.get(CallSession, active_session_id)
                    if not session:
                        continue
                    audio_bytes = base64.b64decode(payload.payload.data)
                    audio_buffers.setdefault(session.id, bytearray()).extend(audio_bytes)
                    analysis = container.emotion_analyzer.analyze_audio_bytes(
                        audio_bytes=audio_bytes,
                        session_score=session.emotion_score,
                        sample_rate=16000,
                    )
                    session.emotion_score = analysis.updated_session_score
                    session.latest_emotion_delta = analysis.emotion_delta
                    db.add(
                        EmotionSample(
                            session_id=session.id,
                            angry_probability=analysis.angry_probability,
                            calm_probability=analysis.calm_probability,
                            emotion_delta=analysis.emotion_delta,
                            session_score=analysis.updated_session_score,
                        )
                    )
                    await publish(
                        OutboundEvent(
                            type="emotion.update",
                            session_id=session.id,
                            payload={
                                "angry_probability": analysis.angry_probability,
                                "calm_probability": analysis.calm_probability,
                                "emotion_delta": analysis.emotion_delta,
                                "emotion_score": analysis.updated_session_score,
                            },
                        )
                    )
                    decision = container.handoff_service.evaluate(session, stt_confidence=None)
                    if decision.triggered:
                        container.orchestrator.cancel_main_route(session.id)
                        await container.orchestrator._trigger_handoff(
                            db,
                            session,
                            decision.reason or "Risk skoru esigi asildi",
                            publish,
                        )
                        await publish(
                            OutboundEvent(
                                type="session.state",
                                session_id=session.id,
                                payload={"state": session.state},
                            )
                        )
                    await db.commit()

                elif message_type == "transcript.partial" and active_session_id:
                    payload = TranscriptPartialEvent.model_validate(message)
                    await publish(
                        OutboundEvent(
                            type="transcript.partial",
                            session_id=active_session_id,
                            payload={"text": payload.payload.text},
                        )
                    )

                elif message_type == "transcript.final" and active_session_id:
                    payload = TranscriptFinalEvent.model_validate(message)
                    session = await db.get(CallSession, active_session_id)
                    if not session:
                        continue
                    final_text = payload.payload.text.strip()
                    if not final_text and active_session_id in audio_buffers:
                        transcribed = await container.stt_adapter.transcribe_audio(bytes(audio_buffers[active_session_id]))
                        final_text = transcribed.text
                    segment = await container.stt_adapter.validate_segment(final_text, None)
                    logger.info("transcript.final call_id=%s text=%s", session.id, segment.text)
                    await container.orchestrator.handle_transcript_final(
                        db=db,
                        session=session,
                        transcript=segment.text,
                        stt_confidence=segment.confidence,
                        publish=publish,
                    )
                    await publish(
                        OutboundEvent(
                            type="session.state",
                            session_id=session.id,
                            payload={"state": session.state},
                        )
                    )
                    await db.commit()

                elif message_type == "session.end" and active_session_id:
                    SessionEndEvent.model_validate(message)
                    session = await db.scalar(
                        select(CallSession).where(CallSession.id == active_session_id)
                    )
                    if not session:
                        continue
                    session.state = SessionState.COMPLETED if session.state == SessionState.LIVE else session.state
                    session.ended_at = datetime.utcnow()
                    await db.commit()
                    await publish(
                        OutboundEvent(
                            type="judge.queued",
                            session_id=session.id,
                            payload={"state": session.state},
                        )
                    )
                    audio_buffers.pop(session.id, None)
                    asyncio.create_task(_run_post_call_pipeline(container, session.id))

        except WebSocketDisconnect:
            active_sockets.discard(websocket)
            if active_session_id:
                audio_buffers.pop(active_session_id, None)
            return
        except Exception:
            active_sockets.discard(websocket)
            if active_session_id:
                audio_buffers.pop(active_session_id, None)
            raise


async def _run_post_call_pipeline(container: ServiceContainer, session_id: str) -> None:
    async with container.session_factory() as db:
        session = await db.scalar(
            select(CallSession)
            .options(
                selectinload(CallSession.turns),
                selectinload(CallSession.judge_evaluation),
                selectinload(CallSession.dpo_candidate),
            )
            .where(CallSession.id == session_id)
        )
        if not session:
            return
        logger.info("post_call_pipeline.start call_id=%s", session.id)
        evaluation = await container.judge_service.evaluate_session(db, session)
        if evaluation:
            await container.dpo_builder.create_candidate(db, session, evaluation.score)
        logger.info("post_call_pipeline.done call_id=%s judge_written=%s dpo_written=%s", session.id, evaluation is not None, session.dpo_candidate is not None)
        await db.commit()
