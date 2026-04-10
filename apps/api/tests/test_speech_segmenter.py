from pathlib import Path

from src.core.config import Settings
from src.services.speech_segmenter import FireRedVADService, HeuristicVADService, SILERO_MIN_SAMPLES, SileroVADService, SpeechSegmenter, build_vad_service


class FakeVADService:
    def score_pcm16(self, audio_bytes: bytes, *, stream_key: str = "default") -> float:
        del stream_key
        return 0.9 if any(audio_bytes) else 0.0

    def reset_stream(self, stream_key: str) -> None:
        del stream_key


def test_speech_segmenter_waits_for_silence_before_finalizing():
    settings = Settings(
        silero_vad_frame_ms=20,
        silero_vad_start_threshold=0.5,
        silero_vad_end_threshold=0.3,
        silero_vad_positive_frames_required=2,
        silero_vad_pre_roll_ms=20,
        silero_vad_min_silence_ms=60,
        silero_vad_max_utterance_ms=4000,
    )
    segmenter = SpeechSegmenter(settings, vad_service=FakeVADService())
    speech_frame = b"\x01\x00" * int(settings.silero_vad_frame_ms * 16000 / 1000)
    silence_frame = b"\x00\x00" * int(settings.silero_vad_frame_ms * 16000 / 1000)

    result = segmenter.process_chunk("call", speech_frame * 3)
    assert result.speech_active is True
    assert result.completed_segments == []

    result = segmenter.process_chunk("call", silence_frame * 2)
    assert result.completed_segments == []

    result = segmenter.process_chunk("call", silence_frame)
    assert len(result.completed_segments) == 1
    assert result.speech_active is False


def test_force_start_seeds_active_segment():
    settings = Settings()
    segmenter = SpeechSegmenter(settings, vad_service=FakeVADService())

    seeded = segmenter.force_start("call", b"\x01\x00" * 320)

    assert seeded
    result = segmenter.process_chunk("call", b"\x00\x00" * 320)
    assert result.speech_active is True or result.completed_segments


def test_segmenter_raises_interrupt_when_vad_starts_during_agent_playback():
    settings = Settings(
        silero_vad_frame_ms=20,
        silero_vad_start_threshold=0.5,
        silero_vad_end_threshold=0.3,
        silero_vad_positive_frames_required=2,
        silero_vad_pre_roll_ms=20,
    )
    segmenter = SpeechSegmenter(settings, vad_service=FakeVADService())
    speech_frame = b"\x01\x00" * int(settings.silero_vad_frame_ms * 16000 / 1000)

    result = segmenter.process_chunk("call", speech_frame * 2, agent_speaking=True)

    assert result.interrupt_detected is True
    assert result.speech_active is True
    assert result.active_audio
    assert result.interrupt_audio == result.active_audio


def test_segmenter_keeps_recent_audio_for_playback_carryover():
    settings = Settings(silero_vad_pre_roll_ms=40)
    segmenter = SpeechSegmenter(settings, vad_service=FakeVADService())
    audio = b"\x01\x00" * 640

    segmenter.process_chunk("call", audio, agent_speaking=True)

    recent_audio = segmenter.take_recent_audio("call")

    assert recent_audio


def test_build_vad_service_defaults_to_silero():
    assert isinstance(build_vad_service(Settings()), SileroVADService)


def test_build_vad_service_supports_heuristic_provider():
    assert isinstance(build_vad_service(Settings(vad_provider="heuristic")), HeuristicVADService)


def test_build_vad_service_supports_firered_provider():
    assert isinstance(build_vad_service(Settings(vad_provider="firered")), FireRedVADService)


def test_firered_resolves_stream_subdirectory(tmp_path: Path):
    root_dir = tmp_path / "FireRedVAD"
    stream_dir = root_dir / "Stream-VAD"
    stream_dir.mkdir(parents=True)
    service = FireRedVADService(Settings(vad_provider="firered", firered_vad_model_dir=str(root_dir)))

    assert service._resolve_model_dir() == stream_dir


def test_firered_accepts_direct_stream_directory(tmp_path: Path):
    stream_dir = tmp_path / "Stream-VAD"
    stream_dir.mkdir(parents=True)
    service = FireRedVADService(Settings(vad_provider="firered", firered_vad_model_dir=str(stream_dir)))

    assert service._resolve_model_dir() == stream_dir


def test_silero_short_chunks_fall_back_to_heuristic():
    service = SileroVADService()
    service._model = object()
    service._torch = None
    short_audio = b"\x01\x00" * (SILERO_MIN_SAMPLES - 1)

    score = service.score_pcm16(short_audio)

    assert 0.0 <= score <= 1.0


def test_silero_runtime_error_falls_back_to_heuristic():
    class BrokenModel:
        def __call__(self, waveform, sample_rate):
            raise RuntimeError("boom")

    service = SileroVADService()
    service._model = BrokenModel()
    service._torch = __import__("torch")
    audio = b"\x01\x00" * SILERO_MIN_SAMPLES

    score = service.score_pcm16(audio)

    assert 0.0 <= score <= 1.0
