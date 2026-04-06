from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field

import numpy as np

from src.core.config import Settings

logger = logging.getLogger(__name__)
SAMPLE_RATE = 16_000


@dataclass(slots=True)
class SpeechSegmentResult:
    active_audio: bytes = b""
    completed_segments: list[bytes] = field(default_factory=list)
    speech_active: bool = False


@dataclass(slots=True)
class _SegmentSessionState:
    frame_buffer: bytearray = field(default_factory=bytearray)
    pre_roll_buffer: bytearray = field(default_factory=bytearray)
    candidate_buffer: bytearray = field(default_factory=bytearray)
    segment_buffer: bytearray = field(default_factory=bytearray)
    positive_frames: int = 0
    silence_frames: int = 0
    speech_active: bool = False


class SileroVADService:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._model = None
        self._disabled = False
        self._torch = None

    def score_pcm16(self, audio_bytes: bytes) -> float:
        if not audio_bytes:
            return 0.0
        model = self._ensure_model()
        if model is None:
            return self._heuristic_score(audio_bytes)

        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0

        torch = self._get_torch()
        waveform = torch.from_numpy(pcm)
        with torch.inference_mode():
            score = model(waveform, SAMPLE_RATE)
        if hasattr(score, "item"):
            return float(score.item())
        return float(score)

    def _ensure_model(self):
        with self._lock:
            if self._disabled:
                return None
            if self._model is not None:
                return self._model
            try:
                try:
                    from silero_vad import load_silero_vad

                    self._model = load_silero_vad()
                except Exception:
                    torch = self._get_torch()
                    torch.set_num_threads(1)
                    self._model, _ = torch.hub.load(
                        repo_or_dir="snakers4/silero-vad",
                        model="silero_vad",
                        trust_repo=True,
                    )
            except Exception:
                logger.exception("silero_vad_init_failed")
                self._disabled = True
                self._model = None
            return self._model

    def _get_torch(self):
        if self._torch is None:
            import torch

            self._torch = torch
        return self._torch

    def _heuristic_score(self, audio_bytes: bytes) -> float:
        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0
        rms = float(np.sqrt(np.mean(np.square(pcm))) + 1e-8)
        peak = float(np.max(np.abs(pcm)) + 1e-8)
        score = min(1.0, (rms / 0.03) * 0.7 + (peak / 0.18) * 0.3)
        return max(0.0, min(1.0, score))


class SpeechSegmenter:
    def __init__(
        self,
        settings: Settings,
        *,
        vad_service: SileroVADService | None = None,
    ) -> None:
        self.settings = settings
        self.vad_service = vad_service or SileroVADService()
        self._sessions: dict[str, _SegmentSessionState] = {}
        self._lock = threading.RLock()
        self._frame_bytes = int(settings.silero_vad_frame_ms * SAMPLE_RATE / 1000) * 2
        self._pre_roll_bytes = int(settings.silero_vad_pre_roll_ms * SAMPLE_RATE / 1000) * 2
        self._min_silence_frames = max(1, settings.silero_vad_min_silence_ms // settings.silero_vad_frame_ms)

    def reset_session(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def force_start(self, session_id: str, audio_bytes: bytes) -> bytes:
        with self._lock:
            state = self._sessions.setdefault(session_id, _SegmentSessionState())
            state.frame_buffer.clear()
            state.pre_roll_buffer.clear()
            state.candidate_buffer.clear()
            state.segment_buffer = bytearray(audio_bytes)
            state.positive_frames = 0
            state.silence_frames = 0
            state.speech_active = True
            return bytes(state.segment_buffer)

    def force_finalize(self, session_id: str) -> bytes | None:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None or not state.segment_buffer:
                return None
            finalized = bytes(state.segment_buffer)
            self._sessions.pop(session_id, None)
            return finalized

    def process_chunk(self, session_id: str, audio_bytes: bytes) -> SpeechSegmentResult:
        if not audio_bytes:
            return SpeechSegmentResult()
        if not self.settings.silero_vad_enabled:
            return SpeechSegmentResult(active_audio=audio_bytes, completed_segments=[], speech_active=True)

        with self._lock:
            state = self._sessions.setdefault(session_id, _SegmentSessionState())
            state.frame_buffer.extend(audio_bytes)
            completed_segments: list[bytes] = []

            while len(state.frame_buffer) >= self._frame_bytes:
                frame = bytes(state.frame_buffer[: self._frame_bytes])
                del state.frame_buffer[: self._frame_bytes]
                score = self.vad_service.score_pcm16(frame)

                if state.speech_active:
                    state.segment_buffer.extend(frame)
                    if score >= self.settings.silero_vad_end_threshold:
                        state.silence_frames = 0
                    else:
                        state.silence_frames += 1
                        if state.silence_frames >= self._min_silence_frames:
                            completed_segments.append(bytes(state.segment_buffer))
                            self._reset_state(state)
                    if len(state.segment_buffer) >= self.settings.silero_vad_max_utterance_ms * SAMPLE_RATE // 1000 * 2:
                        completed_segments.append(bytes(state.segment_buffer))
                        self._reset_state(state)
                    continue

                state.pre_roll_buffer.extend(frame)
                if len(state.pre_roll_buffer) > self._pre_roll_bytes:
                    del state.pre_roll_buffer[:-self._pre_roll_bytes]

                if score >= self.settings.silero_vad_start_threshold:
                    state.positive_frames += 1
                    state.candidate_buffer.extend(frame)
                    if state.positive_frames >= self.settings.silero_vad_positive_frames_required:
                        state.speech_active = True
                        state.silence_frames = 0
                        state.segment_buffer = bytearray(state.pre_roll_buffer)
                        state.segment_buffer.extend(state.candidate_buffer)
                        state.candidate_buffer.clear()
                else:
                    state.positive_frames = 0
                    state.candidate_buffer.clear()

            return SpeechSegmentResult(
                active_audio=bytes(state.segment_buffer),
                completed_segments=completed_segments,
                speech_active=state.speech_active,
            )

    def _reset_state(self, state: _SegmentSessionState) -> None:
        state.frame_buffer.clear()
        state.pre_roll_buffer.clear()
        state.candidate_buffer.clear()
        state.segment_buffer.clear()
        state.positive_frames = 0
        state.silence_frames = 0
        state.speech_active = False
