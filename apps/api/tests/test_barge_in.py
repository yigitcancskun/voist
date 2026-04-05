from src.core.config import Settings
from src.services.barge_in import BargeInEngine


def _tone_bytes(sample_count: int = 512, amplitude: int = 12_000) -> bytes:
    samples = bytearray()
    for index in range(sample_count):
        value = amplitude if index % 2 == 0 else -amplitude
        samples.extend(int(value).to_bytes(2, "little", signed=True))
    return bytes(samples)


def test_barge_in_requires_consecutive_positive_frames():
    settings = Settings(
        barge_in_vad_frame_ms=20,
        barge_in_positive_frames_required=2,
        barge_in_gate2_window_ms=40,
        barge_in_speech_threshold=0.5,
    )
    engine = BargeInEngine(settings)
    scores = iter([0.75, 0.2, 0.75, 0.75])
    engine._vad_score = lambda _audio: next(scores)  # type: ignore[method-assign]
    engine._speech_score = lambda _audio: 0.95  # type: ignore[method-assign]

    first = engine.process_chunk("s1", _tone_bytes(320), agent_speaking=True, timestamp_ms=1)
    second = engine.process_chunk("s1", _tone_bytes(1280), agent_speaking=True, timestamp_ms=2)

    assert first == []
    assert any(event.kind == "candidate" for event in second)


def test_barge_in_negative_frames_release_candidate():
    settings = Settings(
        barge_in_vad_frame_ms=20,
        barge_in_positive_frames_required=2,
        barge_in_negative_frames_required=2,
        barge_in_gate2_window_ms=400,
        barge_in_speech_threshold=0.99,
    )
    engine = BargeInEngine(settings)
    scores = iter([0.8, 0.8, 0.1, 0.1, 0.8, 0.8])
    engine._vad_score = lambda _audio: next(scores)  # type: ignore[method-assign]
    engine._speech_score = lambda _audio: 0.1  # type: ignore[method-assign]

    first = engine.process_chunk("s1", _tone_bytes(640), agent_speaking=True, timestamp_ms=1)
    second = engine.process_chunk("s1", _tone_bytes(1280), agent_speaking=True, timestamp_ms=2)

    assert any(event.kind == "candidate" for event in first)
    assert any(event.kind == "candidate" for event in second)


def test_barge_in_interrupts_when_speech_score_crosses_threshold():
    settings = Settings(
        barge_in_vad_frame_ms=20,
        barge_in_positive_frames_required=2,
        barge_in_gate2_window_ms=40,
        barge_in_speech_threshold=0.8,
    )
    engine = BargeInEngine(settings)
    engine._vad_score = lambda _audio: 0.9  # type: ignore[method-assign]
    engine._speech_score = lambda _audio: 0.95  # type: ignore[method-assign]

    events = engine.process_chunk("s1", _tone_bytes(640), agent_speaking=True, timestamp_ms=10)

    assert any(event.kind == "interrupt" for event in events)
    interrupt = next(event for event in events if event.kind == "interrupt")
    assert interrupt.speech_score == 0.95
    assert interrupt.captured_audio
