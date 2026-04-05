import asyncio
import base64
import io
import logging
import time
import wave
from dataclasses import replace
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
    PlaybackFinishedEvent,
    PlaybackInterruptEvent,
    PlaybackStartedEvent,
    SessionEndEvent,
    SessionStartEvent,
    TranscriptFinalEvent,
    TranscriptPartialEvent,
)
from src.services.session_orchestrator import build_risk_payload

router = APIRouter()
logger = logging.getLogger(__name__)
active_sockets: WeakSet[WebSocket] = WeakSet()
audio_buffers: dict[str, bytearray] = {}
partial_transcript_text: dict[str, str] = {}
partial_transcript_bytes: dict[str, int] = {}
partial_transcript_at: dict[str, float] = {}
emotion_analysis_bytes: dict[str, int] = {}
emotion_analysis_at: dict[str, float] = {}

PARTIAL_STT_MIN_INTERVAL_S = 1.0
PARTIAL_STT_MIN_BUFFER_BYTES = 16000 * 2
PARTIAL_STT_MIN_NEW_BYTES = 16000 * 2
EMOTION_ANALYSIS_MIN_INTERVAL_S = 0.8
EMOTION_ANALYSIS_MIN_BUFFER_BYTES = 16000 * 2
EMOTION_ANALYSIS_MIN_NEW_BYTES = 16000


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

    async def publish_barge_in(
        session_id: str,
        *,
        stage: str,
        timestamp_ms: int,
        vad_score: float | None = None,
        speech_score: float | None = None,
        playback_token: str | None = None,
    ) -> None:
        await publish(
            OutboundEvent(
                type="barge_in.telemetry",
                session_id=session_id,
                payload={
                    "stage": stage,
                    "timestamp_ms": timestamp_ms,
                    "vad_score": vad_score,
                    "speech_score": speech_score,
                    "playback_token": playback_token,
                },
            )
        )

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
                    partial_transcript_text[session.id] = ""
                    partial_transcript_bytes[session.id] = 0
                    partial_transcript_at[session.id] = 0.0
                    emotion_analysis_bytes[session.id] = 0
                    emotion_analysis_at[session.id] = 0.0
                    container.barge_in.reset_session(session.id)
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
                    if container.settings.barge_in_enabled:
                        for event in container.barge_in.process_chunk(
                            session.id,
                            audio_bytes,
                            agent_speaking=container.orchestrator.is_agent_speaking(session.id),
                            timestamp_ms=int(time.time() * 1000),
                        ):
                            if event.kind == "candidate":
                                await publish_barge_in(
                                    session.id,
                                    stage="gate1_candidate",
                                    timestamp_ms=event.timestamp_ms,
                                    vad_score=event.vad_score,
                                )
                                await publish(
                                    OutboundEvent(
                                        type="system.interrupt_candidate",
                                        session_id=session.id,
                                        payload={
                                            "timestamp_ms": event.timestamp_ms,
                                            "vad_score": event.vad_score,
                                        },
                                    )
                                )
                            elif event.kind == "gate2_check":
                                await publish_barge_in(
                                    session.id,
                                    stage="gate2_check",
                                    timestamp_ms=event.timestamp_ms,
                                    vad_score=event.vad_score,
                                )
                            elif event.kind == "gate2_rejected":
                                await publish_barge_in(
                                    session.id,
                                    stage="gate2_rejected",
                                    timestamp_ms=event.timestamp_ms,
                                    vad_score=event.vad_score,
                                    speech_score=event.speech_score,
                                )
                            elif event.kind == "interrupt":
                                playback_token = container.orchestrator.interrupt_response(session.id)
                                audio_buffers[session.id] = bytearray(event.captured_audio)
                                partial_transcript_text[session.id] = ""
                                partial_transcript_bytes[session.id] = 0
                                partial_transcript_at[session.id] = 0.0
                                await publish_barge_in(
                                    session.id,
                                    stage="interrupt_confirmed",
                                    timestamp_ms=event.timestamp_ms,
                                    vad_score=event.vad_score,
                                    speech_score=event.speech_score,
                                    playback_token=playback_token,
                                )
                                await publish(
                                    OutboundEvent(
                                        type="system.interrupt",
                                        session_id=session.id,
                                        payload={
                                            "timestamp_ms": event.timestamp_ms,
                                            "reason": "speech_barge_in",
                                            "speech_score": event.speech_score,
                                            "playback_token": playback_token,
                                        },
                                    )
                                )
                    try:
                        analysis = _maybe_analyze_emotion(
                            container=container,
                            session_id=session.id,
                            session_score=session.emotion_score,
                        )
                        if analysis:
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
                    except Exception:
                        logger.exception("emotion.analyze_failed call_id=%s", session.id)
                    decision = container.handoff_service.evaluate(session, stt_confidence=None)
                    await publish(
                        OutboundEvent(
                            type="risk.update",
                            session_id=session.id,
                            payload=build_risk_payload(decision),
                        )
                    )
                    partial_text = ""
                    if not container.orchestrator.is_agent_speaking(session.id):
                        partial_text = await _maybe_emit_partial_transcript(
                            container=container,
                            session_id=session.id,
                            publish=publish,
                        )
                    if partial_text:
                        decision = container.handoff_service.evaluate(
                            session,
                            stt_confidence=None,
                            transcript=partial_text,
                        )
                        await publish(
                            OutboundEvent(
                                type="risk.update",
                                session_id=session.id,
                                payload=build_risk_payload(decision),
                            )
                        )
                    if decision.triggered:
                        container.orchestrator.cancel_main_route(session.id)
                        await container.orchestrator._trigger_handoff(
                            db,
                            session,
                            decision.reason or "Risk threshold crossed",
                            publish,
                            decision,
                        )
                        await publish(
                            OutboundEvent(
                                type="session.state",
                                session_id=session.id,
                                payload={"state": session.state},
                            )
                        )
                    await db.commit()

                elif message_type == "playback.started" and active_session_id:
                    payload = PlaybackStartedEvent.model_validate(message)
                    container.orchestrator.mark_playback_started(active_session_id, payload.payload.playback_token)

                elif message_type == "playback.finished" and active_session_id:
                    payload = PlaybackFinishedEvent.model_validate(message)
                    container.orchestrator.mark_playback_finished(active_session_id, payload.payload.playback_token)

                elif message_type == "playback.interrupt" and active_session_id:
                    payload = PlaybackInterruptEvent.model_validate(message)
                    session = await db.get(CallSession, active_session_id)
                    if not session:
                        continue
                    playback_token = container.orchestrator.interrupt_response(active_session_id)
                    await publish(
                        OutboundEvent(
                            type="system.interrupt",
                            session_id=active_session_id,
                            payload={
                                "timestamp_ms": int(time.time() * 1000),
                                "reason": "browser_stt_barge_in",
                                "speech_score": 1.0,
                                "playback_token": playback_token or payload.payload.playback_token,
                                "transcript_preview": payload.payload.transcript_preview or "",
                            },
                        )
                    )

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
                    user_wav_bytes: bytes | None = None
                    final_text = payload.payload.text.strip()
                    if not final_text and active_session_id in audio_buffers:
                        user_wav_bytes = _pcm16_to_wav_bytes(bytes(audio_buffers[active_session_id]))
                        try:
                            transcribed = await container.stt_adapter.transcribe_audio(user_wav_bytes)
                            final_text = transcribed.text
                        except Exception:
                            logger.exception("stt.final_transcribe_failed call_id=%s", session.id)
                    if not final_text:
                        final_text = partial_transcript_text.get(active_session_id, "").strip()
                    elif active_session_id in audio_buffers and audio_buffers[active_session_id]:
                        user_wav_bytes = _pcm16_to_wav_bytes(bytes(audio_buffers[active_session_id]))
                    segment = await container.stt_adapter.validate_segment(final_text, None)
                    if not segment.text:
                        segment = replace(
                            segment,
                            text=partial_transcript_text.get(active_session_id, "").strip(),
                        )
                    if not segment.text:
                        audio_buffers[session.id] = bytearray()
                        partial_transcript_text[session.id] = ""
                        partial_transcript_bytes[session.id] = 0
                        partial_transcript_at[session.id] = 0.0
                        continue
                    logger.info("transcript.final call_id=%s text=%s", session.id, segment.text)
                    user_turn = await container.orchestrator.handle_transcript_final(
                        db=db,
                        session=session,
                        transcript=segment.text,
                        stt_confidence=segment.confidence,
                        publish=publish,
                    )
                    try:
                        await container.audio_storage.persist_wav(
                            db,
                            session.id,
                            "user_input",
                            user_wav_bytes,
                            turn_id=user_turn.id,
                        )
                    except Exception:
                        logger.exception("audio_storage.user_input_failed call_id=%s", session.id)
                    await publish(
                        OutboundEvent(
                            type="session.state",
                            session_id=session.id,
                            payload={"state": session.state},
                        )
                    )
                    audio_buffers[session.id] = bytearray()
                    partial_transcript_text[session.id] = ""
                    partial_transcript_bytes[session.id] = 0
                    partial_transcript_at[session.id] = 0.0
                    emotion_analysis_bytes[session.id] = 0
                    emotion_analysis_at[session.id] = 0.0
                    container.barge_in.reset_session(session.id)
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
                    partial_transcript_text.pop(session.id, None)
                    partial_transcript_bytes.pop(session.id, None)
                    partial_transcript_at.pop(session.id, None)
                    emotion_analysis_bytes.pop(session.id, None)
                    emotion_analysis_at.pop(session.id, None)
                    container.barge_in.reset_session(session.id)
                    asyncio.create_task(_run_post_call_pipeline(container, session.id))

        except WebSocketDisconnect:
            active_sockets.discard(websocket)
            if active_session_id:
                audio_buffers.pop(active_session_id, None)
                partial_transcript_text.pop(active_session_id, None)
                partial_transcript_bytes.pop(active_session_id, None)
                partial_transcript_at.pop(active_session_id, None)
                emotion_analysis_bytes.pop(active_session_id, None)
                emotion_analysis_at.pop(active_session_id, None)
                container.barge_in.reset_session(active_session_id)
            return
        except RuntimeError as exc:
            if "WebSocket is not connected" in str(exc):
                active_sockets.discard(websocket)
                if active_session_id:
                    audio_buffers.pop(active_session_id, None)
                    partial_transcript_text.pop(active_session_id, None)
                    partial_transcript_bytes.pop(active_session_id, None)
                    partial_transcript_at.pop(active_session_id, None)
                    emotion_analysis_bytes.pop(active_session_id, None)
                    emotion_analysis_at.pop(active_session_id, None)
                    container.barge_in.reset_session(active_session_id)
                return
            raise
        except Exception:
            logger.exception("websocket.live_session_failed call_id=%s", active_session_id)
            active_sockets.discard(websocket)
            if active_session_id:
                audio_buffers.pop(active_session_id, None)
                partial_transcript_text.pop(active_session_id, None)
                partial_transcript_bytes.pop(active_session_id, None)
                partial_transcript_at.pop(active_session_id, None)
                emotion_analysis_bytes.pop(active_session_id, None)
                emotion_analysis_at.pop(active_session_id, None)
                container.barge_in.reset_session(active_session_id)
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


async def _maybe_emit_partial_transcript(
    container: ServiceContainer,
    session_id: str,
    publish,
) -> str:
    buffer = audio_buffers.get(session_id)
    if not buffer:
        return ""

    now = time.monotonic()
    current_size = len(buffer)
    previous_size = partial_transcript_bytes.get(session_id, 0)
    if current_size < PARTIAL_STT_MIN_BUFFER_BYTES:
        return ""
    if (now - partial_transcript_at.get(session_id, 0.0)) < PARTIAL_STT_MIN_INTERVAL_S:
        return ""
    if (current_size - previous_size) < PARTIAL_STT_MIN_NEW_BYTES:
        return ""

    partial_transcript_at[session_id] = now
    partial_transcript_bytes[session_id] = current_size
    try:
        segment = await container.stt_adapter.transcribe_audio(_pcm16_to_wav_bytes(bytes(buffer)))
    except Exception:
        logger.exception("stt.partial_transcribe_failed call_id=%s", session_id)
        return ""
    text = segment.text.strip()
    if not text or text == partial_transcript_text.get(session_id, ""):
        return ""

    partial_transcript_text[session_id] = text
    await publish(
        OutboundEvent(
            type="transcript.partial",
            session_id=session_id,
            payload={"text": text},
        )
    )
    return text


def _maybe_analyze_emotion(
    *,
    container: ServiceContainer,
    session_id: str,
    session_score: int,
):
    buffer = audio_buffers.get(session_id)
    if not buffer:
        return None

    now = time.monotonic()
    current_size = len(buffer)
    previous_size = emotion_analysis_bytes.get(session_id, 0)
    if current_size < EMOTION_ANALYSIS_MIN_BUFFER_BYTES:
        return None
    if (now - emotion_analysis_at.get(session_id, 0.0)) < EMOTION_ANALYSIS_MIN_INTERVAL_S:
        return None
    if (current_size - previous_size) < EMOTION_ANALYSIS_MIN_NEW_BYTES:
        return None

    emotion_analysis_at[session_id] = now
    emotion_analysis_bytes[session_id] = current_size
    return container.emotion_analyzer.analyze_audio_bytes(
        audio_bytes=bytes(buffer),
        session_score=session_score,
        sample_rate=16000,
    )


def _pcm16_to_wav_bytes(audio_bytes: bytes, sample_rate: int = 16000) -> bytes:
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(audio_bytes)
    return wav_buffer.getvalue()
