import asyncio
import base64
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from src.core.container import ServiceContainer
from src.models.call import CallSession, EmotionSample
from src.models.enums import EventType, SessionState
from src.schemas.session import (
    AudioChunkPayload,
    OutboundEvent,
    SessionEndPayload,
    SessionStartPayload,
    TranscriptFinalPayload,
    TranscriptPartialPayload,
)

router = APIRouter()


@router.websocket("/ws/live-session")
async def live_session_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    container: ServiceContainer = websocket.app.state.container
    active_session_id: str | None = None

    async def publish(event: OutboundEvent) -> None:
        await websocket.send_json(event.model_dump(mode="json"))

    async with container.session_factory() as db:
        try:
            while True:
                message = await websocket.receive_json()
                message_type = message.get("type")

                if message_type == "session.start":
                    payload = SessionStartPayload.model_validate(message)
                    session = CallSession(id=payload.session_id) if payload.session_id else CallSession()
                    db.add(session)
                    await db.flush()
                    active_session_id = session.id
                    await publish(
                        OutboundEvent(
                            type="session.state",
                            session_id=session.id,
                            payload={"state": session.state},
                        )
                    )
                    await db.commit()

                elif message_type == "audio.chunk" and active_session_id:
                    payload = AudioChunkPayload.model_validate(message)
                    session = await db.get(CallSession, active_session_id)
                    if not session:
                        continue
                    audio_bytes = base64.b64decode(payload.audio_b64)
                    analysis = container.emotion_analyzer.analyze_audio_bytes(
                        audio_bytes=audio_bytes,
                        session_score=session.emotion_score,
                        sample_rate=payload.sample_rate,
                    )
                    session.emotion_score = analysis.updated_session_score
                    session.latest_emotion_delta = analysis.emotion_delta
                    session.emotion_samples.append(
                        EmotionSample(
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
                    await db.commit()

                elif message_type == "transcript.partial" and active_session_id:
                    payload = TranscriptPartialPayload.model_validate(message)
                    await publish(
                        OutboundEvent(
                            type="transcript.partial",
                            session_id=active_session_id,
                            payload={"content": payload.content, "confidence": payload.confidence},
                        )
                    )

                elif message_type == "transcript.final" and active_session_id:
                    payload = TranscriptFinalPayload.model_validate(message)
                    session = await db.get(CallSession, active_session_id)
                    if not session:
                        continue
                    segment = await container.stt_adapter.validate_segment(payload.content, payload.confidence)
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
                    SessionEndPayload.model_validate(message)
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
                    asyncio.create_task(_run_post_call_pipeline(container, session.id))

        except WebSocketDisconnect:
            return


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
        evaluation = await container.judge_service.evaluate_session(db, session)
        if evaluation:
            await container.dpo_builder.create_candidate(db, session, evaluation.score)
        await db.commit()
