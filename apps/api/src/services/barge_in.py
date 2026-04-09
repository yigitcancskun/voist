from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock

from src.core.config import Settings
from src.services.speech_segmenter import VADService, build_vad_service

SAMPLE_RATE = 16_000


@dataclass(slots=True)
class BargeInEvent:
    kind: str
    timestamp_ms: int
    vad_score: float | None = None
    speech_score: float | None = None
    captured_audio: bytes = b""
    trailing_audio: bytes = b""


@dataclass(slots=True)
class _SessionState:
    ring_buffer: bytearray = field(default_factory=bytearray)
    frame_buffer: bytearray = field(default_factory=bytearray)
    candidate_audio: bytearray = field(default_factory=bytearray)
    candidate_scores: list[float] = field(default_factory=list)
    positive_frames: int = 0
    negative_frames: int = 0
    candidate_active: bool = False
    candidate_emitted: bool = False


@dataclass(slots=True)
class BargeInProcessResult:
    events: list[BargeInEvent]
    filtered_audio: bytes

    def __iter__(self):
        return iter(self.events)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return self.events == other
        if not isinstance(other, BargeInProcessResult):
            return NotImplemented
        return self.events == other.events and self.filtered_audio == other.filtered_audio


class BargeInEngine:
    def __init__(self, settings: Settings, *, vad_service: VADService | None = None) -> None:
        self.settings = settings
        self._sessions: dict[str, _SessionState] = {}
        self._lock = RLock()
        self._vad_service = vad_service or build_vad_service(settings)
        self._frame_bytes = int(settings.barge_in_vad_frame_ms * SAMPLE_RATE / 1000) * 2
        self._ring_buffer_bytes = int(settings.barge_in_ring_buffer_ms * SAMPLE_RATE / 1000) * 2
        self._pre_roll_bytes = int(settings.barge_in_pre_roll_ms * SAMPLE_RATE / 1000) * 2
        self._confirm_window_bytes = int(settings.barge_in_gate2_window_ms * SAMPLE_RATE / 1000) * 2

    def reset_session(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
        self._vad_service.reset_stream(self._stream_key(session_id))

    def take_recent_audio(self, session_id: str) -> bytes:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None or not state.ring_buffer:
                return b""
            recent_audio = bytes(state.ring_buffer)
            self._clear_candidate(state)
            state.frame_buffer.clear()
            state.ring_buffer.clear()
        self._vad_service.reset_stream(self._stream_key(session_id))
        return recent_audio

    def process_chunk(
        self,
        session_id: str,
        audio_bytes: bytes,
        *,
        agent_speaking: bool,
        timestamp_ms: int,
    ) -> BargeInProcessResult:
        if not audio_bytes:
            return BargeInProcessResult([], b"")

        with self._lock:
            state = self._sessions.setdefault(session_id, _SessionState())
            state.ring_buffer.extend(audio_bytes)
            if len(state.ring_buffer) > self._ring_buffer_bytes:
                del state.ring_buffer[:-self._ring_buffer_bytes]

            if not agent_speaking:
                self._clear_candidate(state)
                state.frame_buffer.clear()
                self._vad_service.reset_stream(self._stream_key(session_id))
                return BargeInProcessResult([], audio_bytes)

            state.frame_buffer.extend(audio_bytes)
            events: list[BargeInEvent] = []

            while len(state.frame_buffer) >= self._frame_bytes:
                frame = bytes(state.frame_buffer[: self._frame_bytes])
                del state.frame_buffer[: self._frame_bytes]
                if not any(frame):
                    self._register_negative_frame(state)
                    continue

                vad_score = self._vad_score(session_id, frame)
                if vad_score >= self.settings.barge_in_vad_threshold:
                    state.positive_frames += 1
                    state.negative_frames = 0
                else:
                    self._register_negative_frame(state)

                if not state.candidate_active and state.positive_frames >= self.settings.barge_in_positive_frames_required:
                    state.candidate_active = True
                    state.candidate_emitted = False
                    state.candidate_audio = bytearray(state.ring_buffer[-self._pre_roll_bytes :])
                    state.candidate_scores = []

                if not state.candidate_active:
                    continue

                state.candidate_audio.extend(frame)
                state.candidate_scores.append(vad_score)
                if not state.candidate_emitted:
                    events.append(BargeInEvent(kind="candidate", timestamp_ms=timestamp_ms, vad_score=vad_score))
                    state.candidate_emitted = True

                if state.negative_frames >= self.settings.barge_in_negative_frames_required:
                    average_score = sum(state.candidate_scores) / max(1, len(state.candidate_scores))
                    events.append(
                        BargeInEvent(
                            kind="rejected",
                            timestamp_ms=timestamp_ms,
                            vad_score=vad_score,
                            speech_score=average_score,
                        )
                    )
                    self._clear_candidate(state)
                    continue

                if len(state.candidate_audio) < self._confirm_window_bytes:
                    continue

                average_score = sum(state.candidate_scores) / max(1, len(state.candidate_scores))
                if average_score >= self.settings.barge_in_speech_threshold:
                    trailing_audio = bytes(state.frame_buffer)
                    captured_audio = bytes(state.candidate_audio)
                    self._clear_candidate(state)
                    state.frame_buffer.clear()
                    events.append(
                        BargeInEvent(
                            kind="interrupt",
                            timestamp_ms=timestamp_ms,
                            vad_score=vad_score,
                            speech_score=average_score,
                            captured_audio=captured_audio,
                            trailing_audio=trailing_audio,
                        )
                    )
                    break

            return BargeInProcessResult(events, audio_bytes)

    def _clear_candidate(self, state: _SessionState) -> None:
        state.candidate_audio.clear()
        state.candidate_scores.clear()
        state.positive_frames = 0
        state.negative_frames = 0
        state.candidate_active = False
        state.candidate_emitted = False

    def _register_negative_frame(self, state: _SessionState) -> None:
        state.negative_frames += 1
        if not state.candidate_active:
            state.positive_frames = 0

    def _vad_score(self, session_id: str, audio_bytes: bytes) -> float:
        return self._vad_service.score_pcm16(audio_bytes, stream_key=self._stream_key(session_id))

    def _stream_key(self, session_id: str) -> str:
        return f"barge_in:{session_id}"
