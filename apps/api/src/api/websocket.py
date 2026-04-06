import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.api.live_events import active_sockets, broadcast_event
from src.core.container import ServiceContainer
from src.schemas.session import (
    AudioChunkEvent,
    PlaybackFinishedEvent,
    PlaybackInterruptEvent,
    PlaybackStartedEvent,
    SessionEndEvent,
    SessionStartEvent,
    TranscriptFinalEvent,
    TranscriptPartialEvent,
)
from src.services.live_session import decode_audio_chunk

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/live-session")
async def live_session_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    active_sockets.add(websocket)
    container: ServiceContainer = websocket.app.state.container
    active_session_id: str | None = None

    try:
        while True:
            message = await websocket.receive_json()
            message_type = message.get("event")

            if message_type == "session.start":
                payload = SessionStartEvent.model_validate(message)
                active_session_id = payload.metadata.call_id
                await container.live_session.start_session(active_session_id, broadcast_event)

            elif message_type == "audio.chunk" and active_session_id:
                payload = AudioChunkEvent.model_validate(message)
                await container.live_session.ingest_audio(
                    active_session_id,
                    decode_audio_chunk(payload.payload.data),
                    broadcast_event,
                )

            elif message_type == "playback.started" and active_session_id:
                payload = PlaybackStartedEvent.model_validate(message)
                await container.live_session.playback_started(active_session_id, payload.payload.playback_token)

            elif message_type == "playback.finished" and active_session_id:
                payload = PlaybackFinishedEvent.model_validate(message)
                await container.live_session.playback_finished(active_session_id, payload.payload.playback_token)

            elif message_type == "playback.interrupt" and active_session_id:
                payload = PlaybackInterruptEvent.model_validate(message)
                await container.live_session.playback_interrupt(
                    active_session_id,
                    payload.payload.playback_token,
                    payload.payload.transcript_preview,
                    broadcast_event,
                )

            elif message_type == "transcript.partial" and active_session_id:
                payload = TranscriptPartialEvent.model_validate(message)
                await container.live_session.publish_partial_transcript(
                    active_session_id,
                    payload.payload.text,
                    broadcast_event,
                )

            elif message_type == "transcript.final" and active_session_id:
                payload = TranscriptFinalEvent.model_validate(message)
                await container.live_session.finalize_transcript(
                    active_session_id,
                    payload.payload.text,
                    broadcast_event,
                )

            elif message_type == "session.end" and active_session_id:
                SessionEndEvent.model_validate(message)
                await container.live_session.end_session(active_session_id)
                await container.rtc_service.close_session(active_session_id)

    except WebSocketDisconnect:
        active_sockets.discard(websocket)
        return
    except RuntimeError as exc:
        if "WebSocket is not connected" in str(exc):
            active_sockets.discard(websocket)
            return
        raise
    except Exception:
        logger.exception("websocket.live_session_failed call_id=%s", active_session_id)
        active_sockets.discard(websocket)
        raise
