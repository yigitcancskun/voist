from __future__ import annotations

import csv
from dataclasses import dataclass, field
from threading import RLock
from typing import Any

import numpy as np

from src.core.config import Settings


@dataclass(slots=True)
class BargeInEvent:
    kind: str
    timestamp_ms: int
    vad_score: float | None = None
    speech_score: float | None = None
    echo_similarity: float | None = None
    echo_state: str | None = None
    captured_audio: bytes = b""


@dataclass(slots=True)
class _SessionState:
    reference_buffer: bytearray = field(default_factory=bytearray)
    ring_buffer: bytearray = field(default_factory=bytearray)
    frame_buffer: bytearray = field(default_factory=bytearray)
    candidate_audio: bytearray = field(default_factory=bytearray)
    positive_frames: int = 0
    negative_frames: int = 0
    candidate_active: bool = False
    candidate_emitted: bool = False
    gate2_checked: bool = False
    gate2_rejected_emitted: bool = False
    last_echo_similarity: float = 0.0
    last_echo_state: str = "customer_speech"
    reference_active: bool = False


@dataclass(slots=True)
class BargeInProcessResult:
    events: list[BargeInEvent]
    filtered_audio: bytes
    echo_similarity: float
    echo_state: str
    reference_active: bool


class BargeInEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._sessions: dict[str, _SessionState] = {}
        self._lock = RLock()
        self._torch: Any | None = None
        self._torchaudio: Any | None = None
        self._silero_model: Any | None = None
        self._silero_failed = False
        self._onnxruntime: Any | None = None
        self._hf_hub_download: Any | None = None
        self._yamnet_session: Any | None = None
        self._yamnet_input_name: str | None = None
        self._yamnet_speech_indexes: list[int] = []
        self._yamnet_failed = False
        self._frame_bytes = int(settings.barge_in_vad_frame_ms * 16_000 / 1000) * 2
        self._ring_buffer_bytes = int(settings.barge_in_ring_buffer_ms * 16_000 / 1000) * 2
        self._pre_roll_bytes = int(settings.barge_in_pre_roll_ms * 16_000 / 1000) * 2
        self._gate2_window_bytes = int(settings.barge_in_gate2_window_ms * 16_000 / 1000) * 2
        self._reference_buffer_bytes = int(settings.barge_in_reference_buffer_ms * 16_000 / 1000) * 2
        self._reference_search_bytes = int(settings.barge_in_reference_search_ms * 16_000 / 1000) * 2

    def reset_session(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def ingest_reference(self, session_id: str, audio_bytes: bytes) -> None:
        if not audio_bytes:
            return

        with self._lock:
            state = self._sessions.setdefault(session_id, _SessionState())
            state.reference_buffer.extend(audio_bytes)
            if len(state.reference_buffer) > self._reference_buffer_bytes:
                del state.reference_buffer[:-self._reference_buffer_bytes]
            state.reference_active = True

    def finish_reference(self, session_id: str) -> None:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None:
                return
            state.reference_active = False

    def process_chunk(
        self,
        session_id: str,
        audio_bytes: bytes,
        *,
        agent_speaking: bool,
        timestamp_ms: int,
    ) -> BargeInProcessResult:
        if not audio_bytes:
            return BargeInProcessResult([], b"", 0.0, "customer_speech", False)

        with self._lock:
            state = self._sessions.setdefault(session_id, _SessionState())
            filtered_audio, echo_similarity, echo_state = self._filter_echo(state, audio_bytes, agent_speaking=agent_speaking)

            state.last_echo_similarity = echo_similarity
            state.last_echo_state = echo_state

            state.ring_buffer.extend(filtered_audio)
            if len(state.ring_buffer) > self._ring_buffer_bytes:
                del state.ring_buffer[:-self._ring_buffer_bytes]

            if not agent_speaking:
                state.frame_buffer.clear()
                state.candidate_audio.clear()
                state.positive_frames = 0
                state.negative_frames = 0
                state.candidate_active = False
                state.candidate_emitted = False
                return BargeInProcessResult([], filtered_audio, echo_similarity, echo_state, state.reference_active)

            state.frame_buffer.extend(filtered_audio)
            events: list[BargeInEvent] = []

            while len(state.frame_buffer) >= self._frame_bytes:
                frame = bytes(state.frame_buffer[:self._frame_bytes])
                del state.frame_buffer[:self._frame_bytes]
                if not frame or not any(frame):
                    continue
                vad_score = self._vad_score(frame)

                if vad_score >= self.settings.barge_in_vad_threshold:
                    state.positive_frames += 1
                    state.negative_frames = 0
                else:
                    state.negative_frames += 1
                    if not state.candidate_active:
                        state.positive_frames = 0

                if not state.candidate_active and state.positive_frames >= self.settings.barge_in_positive_frames_required:
                    state.candidate_active = True
                    state.candidate_emitted = False
                    state.candidate_audio = bytearray(state.ring_buffer[-self._pre_roll_bytes :])

                if state.candidate_active:
                    state.candidate_audio.extend(frame)
                    if not state.candidate_emitted:
                        events.append(
                            BargeInEvent(
                                kind="candidate",
                                timestamp_ms=timestamp_ms,
                                vad_score=vad_score,
                                echo_similarity=state.last_echo_similarity,
                                echo_state=state.last_echo_state,
                            )
                        )
                        state.candidate_emitted = True
                    if len(state.candidate_audio) >= self._gate2_window_bytes:
                        if not state.gate2_checked:
                            events.append(
                                BargeInEvent(
                                    kind="gate2_check",
                                    timestamp_ms=timestamp_ms,
                                    vad_score=vad_score,
                                    echo_similarity=state.last_echo_similarity,
                                    echo_state=state.last_echo_state,
                                )
                            )
                            state.gate2_checked = True
                        speech_score = self._speech_score(bytes(state.candidate_audio[-self._gate2_window_bytes :]))
                        if speech_score >= self.settings.barge_in_speech_threshold:
                            captured = bytes(state.candidate_audio)
                            self._clear_candidate(state)
                            events.append(
                                BargeInEvent(
                                    kind="interrupt",
                                    timestamp_ms=timestamp_ms,
                                    vad_score=vad_score,
                                    speech_score=speech_score,
                                    echo_similarity=state.last_echo_similarity,
                                    echo_state=state.last_echo_state,
                                    captured_audio=captured,
                                )
                            )
                            break
                        if not state.gate2_rejected_emitted:
                            events.append(
                                BargeInEvent(
                                    kind="gate2_rejected",
                                    timestamp_ms=timestamp_ms,
                                    vad_score=vad_score,
                                    speech_score=speech_score,
                                    echo_similarity=state.last_echo_similarity,
                                    echo_state=state.last_echo_state,
                                )
                            )
                            state.gate2_rejected_emitted = True

                if state.candidate_active and state.negative_frames >= self.settings.barge_in_negative_frames_required:
                    self._clear_candidate(state)
                    state.positive_frames = 0

            return BargeInProcessResult(events, filtered_audio, echo_similarity, echo_state, state.reference_active)

    def _filter_echo(self, state: _SessionState, audio_bytes: bytes, *, agent_speaking: bool) -> tuple[bytes, float, str]:
        if not agent_speaking or not state.reference_buffer:
            return audio_bytes, 0.0, "customer_speech"

        mic = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
        if mic.size == 0:
            return b"", 0.0, "customer_speech"

        reference_bytes = bytes(state.reference_buffer)
        candidate = np.frombuffer(reference_bytes, dtype=np.int16).astype(np.float32)
        if candidate.size < mic.size:
            return audio_bytes, 0.0, "customer_speech"

        max_offset_samples = min(candidate.size - mic.size, self._reference_search_bytes // 2)
        step_samples = max(1, self._frame_bytes // 2 // 2)
        best_similarity = -1.0
        best_reference = None

        start_offset = max(0, candidate.size - mic.size - max_offset_samples)
        end_offset = candidate.size - mic.size
        for offset in range(start_offset, end_offset + 1, step_samples):
            reference = candidate[offset : offset + mic.size]
            similarity = self._normalized_similarity(mic, reference)
            if similarity > best_similarity:
                best_similarity = similarity
                best_reference = reference

        if best_reference is None or best_similarity <= 0:
            return audio_bytes, 0.0, "customer_speech"

        scale = float(np.dot(mic, best_reference) / (np.dot(best_reference, best_reference) + 1e-8))
        estimated_echo = best_reference * scale
        residual = mic - estimated_echo
        residual_ratio = self._rms(residual) / (self._rms(mic) + 1e-8)

        if (
            best_similarity >= self.settings.barge_in_echo_suspect_similarity_threshold and
            residual_ratio <= self.settings.barge_in_echo_residual_ratio_threshold
        ):
            echo_state = "echo_suspect"
            filtered = residual * 0.15
        elif best_similarity >= self.settings.barge_in_echo_mixed_similarity_threshold:
            echo_state = "mixed_speech"
            filtered = residual
        else:
            echo_state = "customer_speech"
            filtered = mic

        clipped = np.clip(filtered, -32768, 32767).astype(np.int16)
        return clipped.tobytes(), float(max(0.0, min(1.0, best_similarity))), echo_state

    def _normalized_similarity(self, left: np.ndarray, right: np.ndarray) -> float:
        denominator = float(np.linalg.norm(left) * np.linalg.norm(right)) + 1e-8
        if denominator <= 1e-8:
            return 0.0
        return float(abs(np.dot(left, right)) / denominator)

    def _rms(self, values: np.ndarray) -> float:
        if values.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(values))) + 1e-8)

    def _clear_candidate(self, state: _SessionState) -> None:
        state.candidate_audio.clear()
        state.positive_frames = 0
        state.negative_frames = 0
        state.candidate_active = False
        state.candidate_emitted = False
        state.gate2_checked = False
        state.gate2_rejected_emitted = False

    def _vad_score(self, audio_bytes: bytes) -> float:
        model = self._ensure_silero_model()
        if model is None:
            return self._heuristic_vad_score(audio_bytes)

        torch = self._get_torch()
        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        waveform = torch.from_numpy(pcm)
        with torch.inference_mode():
            score = model(waveform, 16_000)
        if hasattr(score, "item"):
            return float(score.item())
        return float(score)

    def _speech_score(self, audio_bytes: bytes) -> float:
        yamnet_score = self._yamnet_speech_score(audio_bytes)
        if yamnet_score is not None:
            return yamnet_score

        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0

        rms = float(np.sqrt(np.mean(np.square(pcm))) + 1e-8)
        if rms < 0.008:
            return 0.0

        zero_crossings = np.abs(np.diff(np.signbit(pcm))).mean()
        frame_size = 320
        frame_count = max(1, pcm.size // frame_size)
        frames = pcm[: frame_count * frame_size].reshape(frame_count, frame_size)
        frame_rms = np.sqrt(np.mean(np.square(frames), axis=1) + 1e-8)
        voiced_ratio = float(np.mean(frame_rms > max(0.01, rms * 0.45)))

        spectrum = np.fft.rfft(pcm)
        magnitude = np.abs(spectrum) + 1e-8
        flatness = float(np.exp(np.mean(np.log(magnitude))) / np.mean(magnitude))

        score = 0.0
        score += min(0.35, max(0.0, (rms - 0.008) * 10))
        score += 0.25 if 0.02 <= zero_crossings <= 0.22 else 0.05
        score += min(0.3, voiced_ratio * 0.35)
        score += 0.2 if flatness < 0.55 else 0.05
        return max(0.0, min(1.0, score))

    def _yamnet_speech_score(self, audio_bytes: bytes) -> float | None:
        session = self._ensure_yamnet_session()
        if session is None or self._yamnet_input_name is None or not self._yamnet_speech_indexes:
            return None

        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0

        try:
            outputs = session.run(None, {self._yamnet_input_name: pcm})
        except Exception:
            self._yamnet_failed = True
            self._yamnet_session = None
            return None

        scores = outputs[0]
        if scores.ndim != 2 or scores.shape[1] <= max(self._yamnet_speech_indexes):
            return None
        speech_scores = scores[:, self._yamnet_speech_indexes]
        return float(np.max(speech_scores))

    def _heuristic_vad_score(self, audio_bytes: bytes) -> float:
        pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            return 0.0
        rms = float(np.sqrt(np.mean(np.square(pcm))) + 1e-8)
        peak = float(np.max(np.abs(pcm)) + 1e-8)
        zcr = float(np.abs(np.diff(np.signbit(pcm))).mean())
        score = (min(1.0, rms / 0.04) * 0.65) + (min(1.0, peak / 0.2) * 0.2)
        if 0.01 <= zcr <= 0.28:
            score += 0.15
        return max(0.0, min(1.0, score))

    def _ensure_silero_model(self):
        if self._silero_model is not None:
            return self._silero_model
        if self._silero_failed:
            return None

        with self._lock:
            if self._silero_model is not None:
                return self._silero_model
            if self._silero_failed:
                return None
            try:
                torch = self._get_torch()
                model, _ = torch.hub.load(
                    "snakers4/silero-vad",
                    "silero_vad",
                    trust_repo=True,
                    onnx=False,
                )
                self._silero_model = model
            except Exception:
                self._silero_failed = True
                self._silero_model = None
        return self._silero_model

    def _ensure_yamnet_session(self):
        if self._yamnet_session is not None:
            return self._yamnet_session
        if self._yamnet_failed:
            return None

        with self._lock:
            if self._yamnet_session is not None:
                return self._yamnet_session
            if self._yamnet_failed:
                return None
            try:
                ort = self._get_onnxruntime()
                hf_hub_download = self._get_hf_hub_download()
                model_path = hf_hub_download("jafet21/yamnetonnx", "yamnet.onnx")
                class_map_path = hf_hub_download("jafet21/yamnetonnx", "yamnet_class_map.csv")
                session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
                self._yamnet_session = session
                self._yamnet_input_name = session.get_inputs()[0].name
                self._yamnet_speech_indexes = self._load_yamnet_speech_indexes(class_map_path)
                if not self._yamnet_speech_indexes:
                    self._yamnet_failed = True
                    self._yamnet_session = None
            except Exception:
                self._yamnet_failed = True
                self._yamnet_session = None
        return self._yamnet_session

    def _load_yamnet_speech_indexes(self, class_map_path: str) -> list[int]:
        speech_keywords = (
            "speech",
            "conversation",
            "narration",
            "monologue",
            "babbling",
            "shout",
            "bellow",
            "whoop",
            "yell",
            "whisper",
            "scream",
        )
        indexes: list[int] = []
        with open(class_map_path, newline="", encoding="utf-8") as csv_file:
            reader = csv.reader(csv_file)
            next(reader, None)
            for row in reader:
                if len(row) < 3:
                    continue
                label = row[2].strip().lower()
                if any(keyword in label for keyword in speech_keywords):
                    indexes.append(int(row[0]))
        return indexes

    def _get_torch(self):
        if self._torch is None:
            import torch

            self._torch = torch
        return self._torch

    def _get_onnxruntime(self):
        if self._onnxruntime is None:
            import onnxruntime

            self._onnxruntime = onnxruntime
        return self._onnxruntime

    def _get_hf_hub_download(self):
        if self._hf_hub_download is None:
            from huggingface_hub import hf_hub_download

            self._hf_hub_download = hf_hub_download
        return self._hf_hub_download
