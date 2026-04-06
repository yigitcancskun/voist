from src.core.config import Settings
from src.services.speech_segmenter import SpeechSegmenter


class FakeVADService:
    def score_pcm16(self, audio_bytes: bytes) -> float:
        return 0.9 if any(audio_bytes) else 0.0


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
