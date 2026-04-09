from __future__ import annotations

import asyncio
import io
import logging
import wave
from fractions import Fraction
from typing import Any

import numpy as np

from src.schemas.session import OutboundEvent

logger = logging.getLogger(__name__)
WEBRTC_SAMPLE_RATE = 48000
WEBRTC_FRAME_MS = 20

try:
    from aiortc import MediaStreamTrack, RTCIceCandidate, RTCPeerConnection, RTCSessionDescription
    from av import AudioFrame
    from av.audio.resampler import AudioResampler

    AIORTC_AVAILABLE = True
except ImportError:  # pragma: no cover
    RTCIceCandidate = Any  # type: ignore[assignment]
    RTCPeerConnection = Any  # type: ignore[assignment]
    RTCSessionDescription = Any  # type: ignore[assignment]
    MediaStreamTrack = object  # type: ignore[assignment]
    AudioFrame = Any  # type: ignore[assignment]
    AIORTC_AVAILABLE = False


class QueuedAudioTrack(MediaStreamTrack):  # type: ignore[misc]
    kind = "audio"

    def __init__(self) -> None:
        super().__init__()
        self._queue: asyncio.Queue[Any] = asyncio.Queue()
        self._ended = False

    async def recv(self):  # pragma: no cover - requires aiortc runtime
        frame = await self._queue.get()
        if frame is None:
            self.stop()
            raise RuntimeError("Track closed")
        return frame

    async def enqueue_wav(self, audio_bytes: bytes) -> float:
        if not AIORTC_AVAILABLE or not audio_bytes:
            return 0.0

        with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_rate = wav_file.getframerate()
            sample_width = wav_file.getsampwidth()
            frame_count = wav_file.getnframes()
            pcm = wav_file.readframes(frame_count)

        if sample_width != 2:
            return 0.0

        samples = np.frombuffer(pcm, dtype=np.int16)
        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1).astype(np.int16)
        if sample_rate != WEBRTC_SAMPLE_RATE:
            source_positions = np.linspace(0, 1, num=samples.size, endpoint=False)
            target_size = max(1, int(samples.size * WEBRTC_SAMPLE_RATE / sample_rate))
            target_positions = np.linspace(0, 1, num=target_size, endpoint=False)
            samples = np.interp(target_positions, source_positions, samples.astype(np.float32)).astype(np.int16)
            sample_rate = WEBRTC_SAMPLE_RATE

        chunk_size = max(1, int(sample_rate * WEBRTC_FRAME_MS / 1000))
        pts = 0
        for offset in range(0, samples.size, chunk_size):
            chunk = samples[offset : offset + chunk_size]
            if chunk.size == 0:
                continue
            frame = AudioFrame.from_ndarray(chunk.reshape(1, -1), format="s16p", layout="mono")
            frame.sample_rate = sample_rate
            frame.time_base = Fraction(1, sample_rate)
            frame.pts = pts
            pts += chunk.size
            await self._queue.put(frame)

        return frame_count / sample_rate if sample_rate else 0.0

    async def close(self) -> None:
        if self._ended:
            return
        self._ended = True
        await self._queue.put(None)

    def clear(self) -> None:
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break


class RTCSession:
    def __init__(self, session_id: str, peer_connection, outbound_track: QueuedAudioTrack) -> None:
        self.session_id = session_id
        self.peer_connection = peer_connection
        self.outbound_track = outbound_track
        self.remote_audio_task: asyncio.Task[None] | None = None


class RTCService:
    def __init__(self, container) -> None:
        self.container = container
        self._sessions: dict[str, RTCSession] = {}
        self._input_resampler = AudioResampler(format="s16", layout="mono", rate=16000) if AIORTC_AVAILABLE else None

    @property
    def enabled(self) -> bool:
        return self.container.settings.rtc_enabled and AIORTC_AVAILABLE

    async def create_answer(self, session_id: str, offer_sdp: str, offer_type: str, publish) -> dict[str, str]:
        if not self.enabled:
            raise RuntimeError("WebRTC support is unavailable. Install aiortc in the API environment.")

        await self.close_session(session_id)

        peer_connection = RTCPeerConnection()
        outbound_track = QueuedAudioTrack()
        peer_connection.addTrack(outbound_track)
        session = RTCSession(session_id, peer_connection, outbound_track)
        self._sessions[session_id] = session

        @peer_connection.on("track")
        def on_track(track) -> None:  # pragma: no cover - requires aiortc runtime
            if track.kind != "audio":
                return
            session.remote_audio_task = asyncio.create_task(self._consume_remote_audio(session_id, track, publish))

        @peer_connection.on("connectionstatechange")
        async def on_connectionstatechange() -> None:  # pragma: no cover - requires aiortc runtime
            if peer_connection.connectionState in {"failed", "closed", "disconnected"}:
                await self.close_session(session_id)

        await peer_connection.setRemoteDescription(RTCSessionDescription(sdp=offer_sdp, type=offer_type))
        answer = await peer_connection.createAnswer()
        await peer_connection.setLocalDescription(answer)

        while peer_connection.iceGatheringState != "complete":  # pragma: no branch
            await asyncio.sleep(0.05)

        return {
            "sdp": peer_connection.localDescription.sdp,
            "type": peer_connection.localDescription.type,
        }

    async def add_ice_candidate(self, session_id: str, candidate: dict[str, Any]) -> None:
        session = self._sessions.get(session_id)
        if not self.enabled or session is None:
            return
        if not candidate.get("candidate"):
            await session.peer_connection.addIceCandidate(None)
            return
        ice_candidate = RTCIceCandidate(
            candidate=candidate["candidate"],
            sdpMid=candidate.get("sdpMid"),
            sdpMLineIndex=candidate.get("sdpMLineIndex"),
        )
        await session.peer_connection.addIceCandidate(ice_candidate)

    async def enqueue_utterance(self, session_id: str, playback_token: str, utterance, publish) -> bool:
        session = self._sessions.get(session_id)
        if not self.enabled or session is None or not utterance.audio_bytes:
            return False

        duration_s = await session.outbound_track.enqueue_wav(utterance.audio_bytes)
        await self.container.live_session.playback_started(session_id, playback_token)
        await publish(
            OutboundEvent(
                type="playback.started",
                session_id=session_id,
                payload={
                    "playback_token": playback_token,
                    "delivery": "webrtc",
                    "route": utterance.route,
                },
            )
        )

        async def finish_after_playback() -> None:
            await asyncio.sleep(max(0.05, duration_s))
            await self.container.live_session.playback_finished(session_id, playback_token)
            await publish(
                OutboundEvent(
                    type="playback.finished",
                    session_id=session_id,
                    payload={
                        "playback_token": playback_token,
                        "delivery": "webrtc",
                        "route": utterance.route,
                    },
                )
            )

        asyncio.create_task(finish_after_playback())
        return True

    async def close_session(self, session_id: str) -> None:
        session = self._sessions.pop(session_id, None)
        if session is None:
            return
        if session.remote_audio_task is not None:
            session.remote_audio_task.cancel()
        try:
            await session.outbound_track.close()
        except Exception:
            logger.exception("rtc.outbound_track_close_failed session_id=%s", session_id)
        try:
            await session.peer_connection.close()
        except Exception:
            logger.exception("rtc.peer_connection_close_failed session_id=%s", session_id)

    async def close_all(self) -> None:
        for session_id in list(self._sessions):
            await self.close_session(session_id)

    def interrupt_playback(self, session_id: str) -> None:
        session = self._sessions.get(session_id)
        if session is None:
            return
        session.outbound_track.clear()

    async def _consume_remote_audio(self, session_id: str, track, publish) -> None:
        while True:
            try:
                frame = await track.recv()
            except Exception:
                logger.info("rtc.remote_audio_ended session_id=%s", session_id)
                break

            try:
                audio_bytes = self._frame_to_pcm16(frame)
                if audio_bytes:
                    await self.container.live_session.ingest_audio(session_id, audio_bytes, publish)
            except Exception:
                logger.exception("rtc.remote_audio_ingest_failed session_id=%s", session_id)

    def _frame_to_pcm16(self, frame) -> bytes:
        if self._input_resampler is None:
            return b""
        resampled_frames = self._input_resampler.resample(frame)
        if not resampled_frames:
            return b""
        chunks: list[bytes] = []
        for resampled in resampled_frames:
            pcm = resampled.to_ndarray()
            chunks.append(np.ascontiguousarray(pcm).tobytes())
        return b"".join(chunks)
