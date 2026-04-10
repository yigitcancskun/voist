from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np

from src.core.config import Settings

logger = logging.getLogger(__name__)
SAMPLE_RATE = 16_000
SILERO_MIN_SAMPLES = 512


@dataclass(slots=True)
class SpeechSegmentResult:
    active_audio: bytes = b""
    completed_segments: list[bytes] = field(default_factory=list)
    speech_active: bool = False
    interrupt_detected: bool = False
    interrupt_audio: bytes = b""
    interrupt_score: float | None = None


@dataclass(slots=True)
class _SegmentSessionState:
    frame_buffer: bytearray = field(default_factory=bytearray)
    pre_roll_buffer: bytearray = field(default_factory=bytearray)
    candidate_buffer: bytearray = field(default_factory=bytearray)
    segment_buffer: bytearray = field(default_factory=bytearray)
    recent_audio_buffer: bytearray = field(default_factory=bytearray)
    positive_frames: int = 0
    silence_frames: int = 0
    speech_active: bool = False


class VADService(Protocol):
    def score_pcm16(self, audio_bytes: bytes, *, stream_key: str = "default") -> float: ...

    def reset_stream(self, stream_key: str) -> None: ...


class HeuristicVADService:
    def score_pcm16(self, audio_bytes: bytes, *, stream_key: str = "default") -> float:
        del stream_key
        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0
        rms = float(np.sqrt(np.mean(np.square(pcm))) + 1e-8)
        peak = float(np.max(np.abs(pcm)) + 1e-8)
        score = min(1.0, (rms / 0.03) * 0.7 + (peak / 0.18) * 0.3)
        return max(0.0, min(1.0, score))

    def reset_stream(self, stream_key: str) -> None:
        del stream_key


class SileroVADService:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._model = None
        self._disabled = False
        self._torch = None
        self._heuristic = HeuristicVADService()

    def score_pcm16(self, audio_bytes: bytes, *, stream_key: str = "default") -> float:
        del stream_key
        if not audio_bytes:
            return 0.0
        model = self._ensure_model()
        if model is None:
            return self._heuristic.score_pcm16(audio_bytes)

        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0
        if pcm.size < SILERO_MIN_SAMPLES:
            return self._heuristic.score_pcm16(audio_bytes)

        torch = self._get_torch()
        waveform = torch.from_numpy(pcm)
        try:
            with torch.inference_mode():
                score = model(waveform, SAMPLE_RATE)
        except Exception:
            logger.exception("silero_vad_score_failed")
            return self._heuristic.score_pcm16(audio_bytes)
        if hasattr(score, "item"):
            return float(score.item())
        return float(score)

    def reset_stream(self, stream_key: str) -> None:
        del stream_key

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


class FireRedVADService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._stream_vads: dict[str, object] = {}
        self._disabled = False
        self._heuristic = HeuristicVADService()

    def score_pcm16(self, audio_bytes: bytes, *, stream_key: str = "default") -> float:
        if not audio_bytes:
            return 0.0
        stream_vad = self._ensure_stream_vad(stream_key)
        if stream_vad is None:
            return self._heuristic.score_pcm16(audio_bytes)

        try:
            pcm = np.frombuffer(audio_bytes, dtype=np.int16)
            process = getattr(stream_vad, "process", None)
            if callable(process):
                result = process(pcm)
                return self._coerce_score(result)
        except Exception:
            logger.exception("firered_vad_process_failed", extra={"stream_key": stream_key})
            self.reset_stream(stream_key)
        return self._heuristic.score_pcm16(audio_bytes)

    def reset_stream(self, stream_key: str) -> None:
        with self._lock:
            self._stream_vads.pop(stream_key, None)

    def _ensure_stream_vad(self, stream_key: str) -> object | None:
        with self._lock:
            if self._disabled:
                return None
            stream_vad = self._stream_vads.get(stream_key)
            if stream_vad is not None:
                return stream_vad

            model_dir = self._resolve_model_dir()
            if not model_dir.exists():
                logger.warning("firered_vad_model_dir_missing", extra={"model_dir": str(model_dir)})
                return None

            try:
                from fireredvad import FireRedStreamVad, FireRedStreamVadConfig

                config = FireRedStreamVadConfig(
                    use_gpu=self._settings.firered_vad_use_gpu,
                    smooth_window_size=self._settings.firered_vad_smooth_window_size,
                    speech_threshold=self._settings.firered_vad_speech_threshold,
                    pad_start_frame=self._settings.firered_vad_pad_start_frame,
                    min_speech_frame=self._settings.firered_vad_min_speech_frame,
                    max_speech_frame=self._settings.firered_vad_max_speech_frame,
                    min_silence_frame=self._settings.firered_vad_min_silence_frame,
                    chunk_max_frame=self._settings.firered_vad_chunk_max_frame,
                )
                stream_vad = FireRedStreamVad.from_pretrained(str(model_dir), config)
            except Exception:
                logger.exception("firered_vad_init_failed", extra={"model_dir": str(model_dir)})
                self._disabled = True
                return None

            self._stream_vads[stream_key] = stream_vad
            return stream_vad

    def _resolve_model_dir(self) -> Path:
        model_dir = Path(self._settings.firered_vad_model_dir)
        if model_dir.name == "Stream-VAD":
            return model_dir
        stream_subdir = model_dir / "Stream-VAD"
        if stream_subdir.exists():
            return stream_subdir
        return model_dir

    def _coerce_score(self, result: object) -> float:
        if hasattr(result, "item"):
            return float(result.item())
        if isinstance(result, (float, int)):
            return float(result)
        if isinstance(result, dict):
            for key in ("speech_prob", "prob", "score", "speech_score"):
                value = result.get(key)
                if isinstance(value, (float, int)):
                    return float(value)
        if isinstance(result, (list, tuple)) and result:
            tail = result[-1]
            if isinstance(tail, (float, int)):
                return float(tail)
            if hasattr(tail, "item"):
                return float(tail.item())
            if isinstance(tail, np.ndarray) and tail.size:
                return float(tail.reshape(-1)[-1])
        if isinstance(result, np.ndarray) and result.size:
            return float(result.reshape(-1)[-1])
        raise TypeError(f"Unsupported FireRedVAD result type: {type(result)!r}")


def build_vad_service(settings: Settings) -> VADService:
    provider = settings.vad_provider.lower()
    if provider == "silero":
        return SileroVADService()
    if provider == "firered":
        return FireRedVADService(settings)
    if provider == "heuristic":
        return HeuristicVADService()
    logger.warning("unknown_vad_provider_falling_back_to_silero", extra={"provider": settings.vad_provider})
    return SileroVADService()


class SpeechSegmenter:
    def __init__(
        self,
        settings: Settings,
        *,
        vad_service: VADService | None = None,
    ) -> None:
        self.settings = settings
        self.vad_service = vad_service or build_vad_service(settings)
        self._sessions: dict[str, _SegmentSessionState] = {}
        self._lock = threading.RLock()
        self._frame_bytes = int(settings.silero_vad_frame_ms * SAMPLE_RATE / 1000) * 2
        self._pre_roll_bytes = int(settings.silero_vad_pre_roll_ms * SAMPLE_RATE / 1000) * 2
        self._min_silence_frames = max(1, settings.silero_vad_min_silence_ms // settings.silero_vad_frame_ms)
        self._recent_audio_bytes = max(self._pre_roll_bytes, int(settings.barge_in_pre_roll_ms * SAMPLE_RATE / 1000) * 2)

    def reset_session(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
        self.vad_service.reset_stream(self._stream_key(session_id))

    def force_start(self, session_id: str, audio_bytes: bytes) -> bytes:
        with self._lock:
            state = self._sessions.setdefault(session_id, _SegmentSessionState())
            state.frame_buffer.clear()
            state.pre_roll_buffer.clear()
            state.candidate_buffer.clear()
            state.segment_buffer = bytearray(audio_bytes)
            state.recent_audio_buffer = bytearray(audio_bytes[-self._recent_audio_bytes :])
            state.positive_frames = 0
            state.silence_frames = 0
            state.speech_active = True
            return bytes(state.segment_buffer)

    def take_recent_audio(self, session_id: str) -> bytes:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None or not state.recent_audio_buffer:
                return b""
            return bytes(state.recent_audio_buffer)

    def force_finalize(self, session_id: str) -> bytes | None:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None or not state.segment_buffer:
                return None
            finalized = bytes(state.segment_buffer)
            self._sessions.pop(session_id, None)
            return finalized

    def process_chunk(self, session_id: str, audio_bytes: bytes, *, agent_speaking: bool = False) -> SpeechSegmentResult:
        if not audio_bytes:
            return SpeechSegmentResult()
        if not self.settings.silero_vad_enabled:
            return SpeechSegmentResult(active_audio=audio_bytes, completed_segments=[], speech_active=True)

        with self._lock:
            state = self._sessions.setdefault(session_id, _SegmentSessionState())
            state.frame_buffer.extend(audio_bytes)
            state.recent_audio_buffer.extend(audio_bytes)
            if len(state.recent_audio_buffer) > self._recent_audio_bytes:
                del state.recent_audio_buffer[:-self._recent_audio_bytes]
            completed_segments: list[bytes] = []
            interrupt_detected = False
            interrupt_audio = b""
            interrupt_score: float | None = None

            while len(state.frame_buffer) >= self._frame_bytes:
                frame = bytes(state.frame_buffer[: self._frame_bytes])
                del state.frame_buffer[: self._frame_bytes]
                score = self.vad_service.score_pcm16(frame, stream_key=self._stream_key(session_id))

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
                        if agent_speaking:
                            interrupt_detected = True
                            interrupt_audio = bytes(state.segment_buffer)
                            interrupt_score = score
                        state.candidate_buffer.clear()
                else:
                    state.positive_frames = 0
                    state.candidate_buffer.clear()

            return SpeechSegmentResult(
                active_audio=bytes(state.segment_buffer),
                completed_segments=completed_segments,
                speech_active=state.speech_active,
                interrupt_detected=interrupt_detected,
                interrupt_audio=interrupt_audio,
                interrupt_score=interrupt_score,
            )

    def _reset_state(self, state: _SegmentSessionState) -> None:
        state.frame_buffer.clear()
        state.pre_roll_buffer.clear()
        state.candidate_buffer.clear()
        state.segment_buffer.clear()
        state.positive_frames = 0
        state.silence_frames = 0
        state.speech_active = False

    def _stream_key(self, session_id: str) -> str:
        return f"segmenter:{session_id}"
