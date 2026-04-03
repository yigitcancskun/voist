import torch

from src.core.config import Settings
from src.services.emotion_analyzer import EmotionAnalyzerService


class FakeExtractor:
    sampling_rate = 16000

    def __call__(self, waveform, sampling_rate, return_tensors):
        return {"input_values": torch.tensor([waveform], dtype=torch.float32)}


class FakeModelOutput:
    def __init__(self, logits):
        self.logits = logits


class FakeModel:
    config = type("Config", (), {"id2label": {0: "Angry", 1: "Calm"}})()

    def __call__(self, **kwargs):
        return FakeModelOutput(torch.tensor([[1.0, 3.0]]))


def test_emotion_analyzer_clamps_score_and_delta():
    service = EmotionAnalyzerService(Settings(emotion_weight=20))
    service._extractor = FakeExtractor()
    service._model = FakeModel()

    result = service.analyze_audio_bytes((b"\x00\x00" * 16000), session_score=95, sample_rate=16000)

    assert result.calm_probability > result.angry_probability
    assert result.updated_session_score == 100
    assert result.emotion_delta > 0

