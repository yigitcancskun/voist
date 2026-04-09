from __future__ import annotations

import base64
import io
import logging
import re
import time
import wave
from dataclasses import replace
from datetime import datetime

import numpy as np
from sqlalchemy import select

from src.models.call import CallSession
from src.models.enums import SessionState
from src.schemas.session import OutboundEvent

logger = logging.getLogger(__name__)

PARTIAL_STT_MIN_INTERVAL_S = 1.0
PARTIAL_STT_MIN_BUFFER_BYTES = 16000 * 2
PARTIAL_STT_MIN_NEW_BYTES = 16000 * 2
MIN_SPEECH_RMS = 0.009
MIN_SPEECH_PEAK = 0.045
MIN_SPEECH_VOICED_RATIO = 0.12
DUPLICATE_TRANSCRIPT_WINDOW_S = 8.0


class LiveSessionService:
    def __init__(self, container) -> None:
        self.container = container
        self.audio_buffers: dict[str, bytearray] = {}
        self.raw_audio_buffers: dict[str, bytearray] = {}
        self.partial_transcript_text: dict[str, str] = {}
        self.partial_transcript_bytes: dict[str, int] = {}
        self.partial_transcript_at: dict[str, float] = {}
        self.last_final_transcript_signature: dict[str, str] = {}
        self.last_final_transcript_at: dict[str, float] = {}

    async def start_session(self, session_id: str, publish) -> None:
        async with self.container.session_factory() as db:
            session = await db.get(CallSession, session_id)
            if session is None:
                session = CallSession(id=session_id)
                db.add(session)
                await db.flush()
            self.audio_buffers[session.id] = bytearray()
            self.raw_audio_buffers[session.id] = bytearray()
            self.partial_transcript_text[session.id] = ""
            self.partial_transcript_bytes[session.id] = 0
            self.partial_transcript_at[session.id] = 0.0
            self.last_final_transcript_signature[session.id] = ""
            self.last_final_transcript_at[session.id] = 0.0
            self.container.barge_in.reset_session(session.id)
            logger.info("session.start call_id=%s", session.id)
            await publish(
                OutboundEvent(
                    type="session.state",
                    session_id=session.id,
                    payload={"state": session.state},
                )
            )
            await db.commit()

    async def ingest_audio(self, session_id: str, audio_bytes: bytes, publish) -> None:
        completed_segments: list[bytes] = []
        async with self.container.session_factory() as db:
            session = await db.get(CallSession, session_id)
            if not session:
                return

            agent_speaking = self.container.orchestrator.is_agent_speaking(session.id)
            interrupt_confirmed = False
            trailing_audio = b""
            filtered_audio = audio_bytes
            if self.container.settings.barge_in_enabled:
                result = self.container.barge_in.process_chunk(
                    session.id,
                    audio_bytes,
                    agent_speaking=agent_speaking,
                    timestamp_ms=int(time.time() * 1000),
                )
                filtered_audio = result.filtered_audio
                for event in result.events:
                    await self._publish_barge_in(session.id, event, publish)
                    if event.kind == "candidate":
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
                    elif event.kind == "interrupt":
                        interrupt_confirmed = True
                        trailing_audio = event.trailing_audio
                        playback_token = self.container.orchestrator.interrupt_response(session.id)
                        self.container.rtc_service.interrupt_playback(session.id)
                        seeded_audio = self.container.speech_segmenter.force_start(session.id, event.captured_audio)
                        self.audio_buffers[session.id] = bytearray(seeded_audio)
                        self.raw_audio_buffers[session.id] = bytearray(seeded_audio)
                        self.partial_transcript_text[session.id] = ""
                        self.partial_transcript_bytes[session.id] = 0
                        self.partial_transcript_at[session.id] = 0.0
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

            partial_text = ""
            if not agent_speaking or interrupt_confirmed:
                post_interrupt_audio = trailing_audio if interrupt_confirmed and trailing_audio else filtered_audio
                segment_result = self.container.speech_segmenter.process_chunk(session.id, post_interrupt_audio)
                self.audio_buffers[session.id] = bytearray(segment_result.active_audio)
                self.raw_audio_buffers[session.id] = bytearray(segment_result.active_audio)
                completed_segments.extend(segment_result.completed_segments)
                if interrupt_confirmed:
                    await publish(
                        OutboundEvent(
                            type="barge_in.telemetry",
                            session_id=session.id,
                            payload={"stage": "collecting_post_interrupt"},
                        )
                    )
                partial_text = await self._maybe_emit_partial_transcript(session.id, publish)
            decision = self.container.handoff_service.evaluate(partial_text if partial_text else None)
            if decision.triggered:
                self.container.orchestrator.cancel_main_route(session.id)
                await self.container.orchestrator._trigger_handoff(  # noqa: SLF001
                    db,
                    session,
                    None,
                    decision.reason or "Risk threshold crossed",
                    publish,
                    handoff_decision=decision,
                )
                await publish(
                    OutboundEvent(
                        type="session.state",
                        session_id=session.id,
                        payload={"state": session.state},
                    )
                )
            await db.commit()

        for segment_audio in completed_segments:
            self.audio_buffers[session_id] = bytearray(segment_audio)
            self.raw_audio_buffers[session_id] = bytearray(segment_audio)
            await self.finalize_transcript(session_id, "", publish)
            await publish(
                OutboundEvent(
                    type="barge_in.telemetry",
                    session_id=session_id,
                    payload={"stage": "finalized"},
                )
            )

    async def publish_partial_transcript(self, session_id: str, text: str, publish) -> None:
        await publish(
            OutboundEvent(
                type="transcript.partial",
                session_id=session_id,
                payload={"text": text},
            )
        )

    async def finalize_transcript(self, session_id: str, text: str, publish) -> None:
        async with self.container.session_factory() as db:
            session = await db.get(CallSession, session_id)
            if not session:
                return

            user_wav_bytes: bytes | None = None
            filtered_buffer = bytes(self.audio_buffers.get(session_id, bytearray()))
            raw_buffer = bytes(self.raw_audio_buffers.get(session_id, bytearray()))
            final_text = text.strip()
            filtered_has_speech = self._has_speech_energy(filtered_buffer)
            raw_has_speech = self._has_speech_energy(raw_buffer)
            if not final_text and filtered_buffer and filtered_has_speech:
                user_wav_bytes = _pcm16_to_wav_bytes(filtered_buffer)
                try:
                    transcribed = await self.container.stt_adapter.transcribe_audio(user_wav_bytes)
                    final_text = transcribed.text
                except Exception:
                    logger.exception("stt.final_transcribe_failed call_id=%s", session.id)
            if not final_text and raw_buffer and raw_buffer != filtered_buffer and raw_has_speech:
                user_wav_bytes = _pcm16_to_wav_bytes(raw_buffer)
                try:
                    transcribed = await self.container.stt_adapter.transcribe_audio(user_wav_bytes)
                    final_text = transcribed.text
                except Exception:
                    logger.exception("stt.final_transcribe_failed_raw call_id=%s", session.id)
            if not final_text:
                final_text = self.partial_transcript_text.get(session_id, "").strip()
            if raw_buffer:
                user_wav_bytes = _pcm16_to_wav_bytes(raw_buffer)
            elif filtered_buffer:
                user_wav_bytes = _pcm16_to_wav_bytes(filtered_buffer)

            segment = await self.container.stt_adapter.validate_segment(final_text, None)
            if not segment.text:
                segment = replace(
                    segment,
                    text=self.partial_transcript_text.get(session_id, "").strip(),
                )
            if not segment.text:
                self._reset_buffers(session.id)
                return
            if self._should_skip_duplicate_final(session.id, segment.text):
                logger.info("transcript.final_duplicate_suppressed call_id=%s text=%s", session.id, segment.text)
                self._reset_buffers(session.id)
                return

            logger.info("transcript.final call_id=%s text=%s", session.id, segment.text)
            user_turn = await self.container.orchestrator.handle_transcript_final(
                db=db,
                session=session,
                transcript=segment.text,
                stt_confidence=segment.confidence,
                publish=publish,
            )
            try:
                await self.container.audio_storage.persist_wav(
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
            self.last_final_transcript_signature[session.id] = _normalize_transcript_signature(segment.text)
            self.last_final_transcript_at[session.id] = time.monotonic()
            self._reset_buffers(session.id)
            self.container.barge_in.reset_session(session.id)
            self.container.speech_segmenter.reset_session(session.id)
            await db.commit()

    async def playback_started(self, session_id: str, playback_token: str) -> None:
        self._reset_buffers(session_id)
        self.container.barge_in.reset_session(session_id)
        self.container.speech_segmenter.reset_session(session_id)
        self.container.orchestrator.mark_playback_started(session_id, playback_token)

    async def playback_finished(self, session_id: str, playback_token: str) -> None:
        self.container.orchestrator.mark_playback_finished(session_id, playback_token)
        carryover_audio = self.container.barge_in.take_recent_audio(session_id)
        self._reset_buffers(session_id)
        self.container.speech_segmenter.reset_session(session_id)
        if carryover_audio and self._has_speech_energy(carryover_audio):
            seeded_audio = self.container.speech_segmenter.force_start(session_id, carryover_audio)
            self.audio_buffers[session_id] = bytearray(seeded_audio)
            self.raw_audio_buffers[session_id] = bytearray(seeded_audio)

    async def end_session(self, session_id: str) -> None:
        pending_segment = self.container.speech_segmenter.force_finalize(session_id)
        if pending_segment:
            self.audio_buffers[session_id] = bytearray(pending_segment)
            self.raw_audio_buffers[session_id] = bytearray(pending_segment)
            async def _ignore_publish(_event) -> None:
                return None

            await self.finalize_transcript(session_id, "", _ignore_publish)
        async with self.container.session_factory() as db:
            session = await db.scalar(select(CallSession).where(CallSession.id == session_id))
            if not session:
                self._reset_buffers(session_id)
                self.last_final_transcript_signature.pop(session_id, None)
                self.last_final_transcript_at.pop(session_id, None)
                return
            session.state = SessionState.COMPLETED if session.state == SessionState.LIVE else session.state
            session.ended_at = datetime.utcnow()
            await db.commit()
            self._reset_buffers(session.id)
            self.container.barge_in.reset_session(session.id)
            self.container.speech_segmenter.reset_session(session.id)
            self.last_final_transcript_signature.pop(session.id, None)
            self.last_final_transcript_at.pop(session.id, None)

    async def _publish_barge_in(self, session_id: str, event, publish) -> None:
        stage_map = {
            "candidate": "gate1_candidate",
            "rejected": "rejected",
            "interrupt": "interrupt_confirmed",
        }
        await publish(
            OutboundEvent(
                type="barge_in.telemetry",
                session_id=session_id,
                payload={
                    "stage": stage_map.get(event.kind, event.kind),
                    "timestamp_ms": event.timestamp_ms,
                    "vad_score": event.vad_score,
                    "speech_score": event.speech_score,
                },
            )
        )

    async def _maybe_emit_partial_transcript(self, session_id: str, publish) -> str:
        buffer = self.audio_buffers.get(session_id)
        if not buffer:
            return ""

        now = time.monotonic()
        current_size = len(buffer)
        previous_size = self.partial_transcript_bytes.get(session_id, 0)
        if current_size < PARTIAL_STT_MIN_BUFFER_BYTES:
            return ""
        if (now - self.partial_transcript_at.get(session_id, 0.0)) < PARTIAL_STT_MIN_INTERVAL_S:
            return ""
        if (current_size - previous_size) < PARTIAL_STT_MIN_NEW_BYTES:
            return ""
        if not self._has_speech_energy(bytes(buffer)):
            return ""

        self.partial_transcript_at[session_id] = now
        self.partial_transcript_bytes[session_id] = current_size
        try:
            segment = await self.container.stt_adapter.transcribe_audio(
                _pcm16_to_wav_bytes(bytes(buffer))
            )
        except Exception:
            logger.exception("stt.partial_transcribe_failed call_id=%s", session_id)
            return ""
        text = segment.text.strip()
        if not text or text == self.partial_transcript_text.get(session_id, ""):
            return ""

        self.partial_transcript_text[session_id] = text
        await publish(
            OutboundEvent(
                type="transcript.partial",
                session_id=session_id,
                payload={"text": text},
            )
        )
        return text

    def _reset_buffers(self, session_id: str) -> None:
        self.audio_buffers[session_id] = bytearray()
        self.raw_audio_buffers[session_id] = bytearray()
        self.partial_transcript_text[session_id] = ""
        self.partial_transcript_bytes[session_id] = 0
        self.partial_transcript_at[session_id] = 0.0

    def _has_speech_energy(self, audio_bytes: bytes) -> bool:
        if not audio_bytes or len(audio_bytes) < 3200:
            return False
        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return False
        rms = float(np.sqrt(np.mean(np.square(pcm))) + 1e-8)
        peak = float(np.max(np.abs(pcm)) + 1e-8)
        frame_size = 320
        frame_count = max(1, pcm.size // frame_size)
        frames = pcm[: frame_count * frame_size].reshape(frame_count, frame_size)
        frame_rms = np.sqrt(np.mean(np.square(frames), axis=1) + 1e-8)
        voiced_ratio = float(np.mean(frame_rms > max(MIN_SPEECH_RMS, rms * 0.6)))
        return rms >= MIN_SPEECH_RMS and peak >= MIN_SPEECH_PEAK and voiced_ratio >= MIN_SPEECH_VOICED_RATIO

    def _should_skip_duplicate_final(self, session_id: str, text: str) -> bool:
        signature = _normalize_transcript_signature(text)
        if not signature:
            return False
        previous_signature = self.last_final_transcript_signature.get(session_id, "")
        previous_at = self.last_final_transcript_at.get(session_id, 0.0)
        if signature != previous_signature:
            return False
        return (time.monotonic() - previous_at) <= DUPLICATE_TRANSCRIPT_WINDOW_S


def decode_audio_chunk(data: str) -> bytes:
    return base64.b64decode(data)


def _pcm16_to_wav_bytes(audio_bytes: bytes, sample_rate: int = 16000) -> bytes:
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(audio_bytes)
    return wav_buffer.getvalue()


def _normalize_transcript_signature(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()
