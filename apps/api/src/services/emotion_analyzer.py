from dataclasses import dataclass
from io import BytesIO
from threading import Lock
from typing import Any

import numpy as np
import torch
from transformers.modeling_outputs import SequenceClassifierOutput
from transformers import HubertModel, HubertPreTrainedModel, Wav2Vec2FeatureExtractor

from src.core.config import Settings


@dataclass(slots=True)
class EmotionAnalysisResult:
    angry_probability: float
    calm_probability: float
    emotion_delta: int
    updated_session_score: int


class EmotionAnalyzerService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._extractor = None
        self._model = None
        self._lock = Lock()
        self._torch: Any | None = None
        self._torchaudio: Any | None = None

    def warmup(self) -> None:
        self._ensure_model()

    def analyze_audio_bytes(
        self,
        audio_bytes: bytes,
        session_score: int,
        sample_rate: int | None = None,
    ) -> EmotionAnalysisResult:
        torch = self._get_torch()
        waveform, detected_rate = self._decode_audio(audio_bytes, sample_rate)
        extractor, model = self._ensure_model()
        target_rate = extractor.sampling_rate
        if detected_rate != target_rate:
            waveform = self._get_torchaudio().functional.resample(waveform, detected_rate, target_rate)

        if waveform.ndim > 1:
            waveform = waveform.mean(dim=0, keepdim=True)

        inputs = extractor(
            waveform.squeeze(0).numpy(),
            sampling_rate=target_rate,
            return_tensors="pt",
        )
        with torch.inference_mode():
            logits = model(**inputs).logits
            probabilities = torch.nn.functional.softmax(logits, dim=-1)[0]

        id2label = model.config.id2label
        angry = 0.0
        calm = 0.0
        for index, probability in enumerate(probabilities.tolist()):
            label = str(id2label[index]).lower()
            if "angry" in label or "kizgin" in label:
                angry = probability
            if "calm" in label or "sakin" in label:
                calm = probability

        confidence_gap = calm - angry
        delta = round(confidence_gap * self.settings.emotion_weight)
        if delta == 0 and abs(confidence_gap) >= 0.02:
            delta = 1 if confidence_gap > 0 else -1
        updated_score = max(0, min(100, session_score + delta))
        return EmotionAnalysisResult(
            angry_probability=round(angry, 4),
            calm_probability=round(calm, 4),
            emotion_delta=delta,
            updated_session_score=updated_score,
        )

    def _decode_audio(self, audio_bytes: bytes, sample_rate: int | None):
        torch = self._get_torch()
        try:
            waveform, detected_rate = self._get_torchaudio().load(BytesIO(audio_bytes))
            return waveform, detected_rate
        except Exception:
            if sample_rate is None:
                raise ValueError("Ham PCM icin sample_rate gerekli.")
            pcm = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            return torch.tensor(pcm).unsqueeze(0), sample_rate

    def _ensure_model(self):
        if self._model is not None and self._extractor is not None:
            return self._extractor, self._model

        with self._lock:
            if self._model is None or self._extractor is None:
                self._extractor = Wav2Vec2FeatureExtractor.from_pretrained(self.settings.emotion_model_id)
                self._model = HubertForSpeechClassification.from_pretrained(self.settings.emotion_model_id)
                self._model.to("cpu")
                self._model.eval()
        return self._extractor, self._model

    def _get_torch(self):
        if self._torch is None:
            try:
                import torch
            except ModuleNotFoundError as exc:
                raise RuntimeError(
                    "PyTorch kurulu degil. `uv sync` sonrasi ortamda `torch` olmali."
                ) from exc
            self._torch = torch
        return self._torch

    def _get_torchaudio(self):
        if self._torchaudio is None:
            try:
                import torchaudio
            except ModuleNotFoundError as exc:
                raise RuntimeError(
                    "torchaudio kurulu degil. `uv sync` sonrasi ortamda `torchaudio` olmali."
                ) from exc
            self._torchaudio = torchaudio
        return self._torchaudio


class HubertClassificationHead(torch.nn.Module):
    def __init__(self, config) -> None:
        super().__init__()
        nn = torch.nn
        self.dropout = nn.Dropout(config.final_dropout)
        self.dense = nn.Linear(config.hidden_size, config.hidden_size)
        self.out_proj = nn.Linear(config.hidden_size, config.num_labels)

    def forward(self, features):
        x = self.dropout(features)
        x = self.dense(x)
        x = torch.tanh(x)
        x = self.dropout(x)
        return self.out_proj(x)


class HubertForSpeechClassification(HubertPreTrainedModel):
    def __init__(self, config):
        super().__init__(config)
        self.hubert = HubertModel(config)
        self.classifier = HubertClassificationHead(config)
        self.post_init()

    def forward(self, input_values, attention_mask=None, output_attentions=None, output_hidden_states=None, return_dict=None):
        outputs = self.hubert(
            input_values,
            attention_mask=attention_mask,
            output_attentions=output_attentions,
            output_hidden_states=output_hidden_states,
            return_dict=True if return_dict is None else return_dict,
        )
        hidden_states = outputs.last_hidden_state
        pooled = self._merge(hidden_states, attention_mask)
        logits = self.classifier(pooled)
        return SequenceClassifierOutput(logits=logits)

    def _merge(self, hidden_states, attention_mask):
        torch = __import__("torch")
        if attention_mask is None:
            return hidden_states.mean(dim=1)
        padding_mask = self.hubert._get_feature_vector_attention_mask(hidden_states.shape[1], attention_mask)
        expanded_mask = padding_mask.unsqueeze(-1).type_as(hidden_states)
        summed = (hidden_states * expanded_mask).sum(dim=1)
        counts = expanded_mask.sum(dim=1).clamp(min=1)
        return summed / counts
