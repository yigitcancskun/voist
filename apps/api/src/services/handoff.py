from __future__ import annotations

import logging
import os
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort

from src.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ToxicityResult:
    label: str
    score: float


@dataclass(slots=True)
class HandoffDecision:
    triggered: bool
    reason: str | None = None
    intent_severity_multiplier: float = 1.0
    toxicity_label: str | None = None
    toxicity_score: float | None = None


class TurkishToxicityClassifier:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        self._session: ort.InferenceSession | None = None
        self._tokenizer = None
        self._toxic_index = 0
        self._initialized = False
        self._disabled = False
        self._input_names: tuple[str, ...] = ()

    def classify(self, text: str) -> ToxicityResult | None:
        normalized = text.strip()
        if not normalized:
            return None
        if not self._ensure_ready():
            return None

        encoded = self._tokenizer(  # type: ignore[operator]
            normalized,
            return_tensors="np",
            truncation=True,
            padding="max_length",
            max_length=self.settings.toxicity_max_length,
        )
        inputs = {
            name: encoded[name].astype(np.int64)
            for name in self._input_names
            if name in encoded
        }
        if not inputs:
            return None

        logits = self._session.run(None, inputs)[0][0]  # type: ignore[union-attr]
        probabilities = _softmax(np.asarray(logits, dtype=np.float32))
        toxic_score = float(probabilities[self._toxic_index])
        label = "toxic" if toxic_score >= 0.5 else "notoxic"
        other_scores = np.delete(probabilities, self._toxic_index)
        score = toxic_score if label == "toxic" else float(np.max(other_scores)) if other_scores.size else 1.0 - toxic_score
        return ToxicityResult(label=label, score=score)

    def _ensure_ready(self) -> bool:
        with self._lock:
            if self._disabled:
                return False
            if self._initialized and self._session is not None and self._tokenizer is not None:
                return True
            try:
                self._load_or_export()
                self._initialized = True
                return self._session is not None and self._tokenizer is not None
            except Exception:
                logger.exception("toxicity_classifier_init_failed model_id=%s", self.settings.toxicity_model_id)
                self._disabled = True
                return False

    def _load_or_export(self) -> None:
        from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer
        import torch

        model_path = Path(self.settings.toxicity_onnx_path)
        model_path.parent.mkdir(parents=True, exist_ok=True)

        config = AutoConfig.from_pretrained(self.settings.toxicity_model_id)
        self._toxic_index = next(
            (
                int(index)
                for index, label in getattr(config, "id2label", {}).items()
                if isinstance(label, str) and label.lower() == "toxic"
            ),
            0,
        )
        self._tokenizer = AutoTokenizer.from_pretrained(self.settings.toxicity_model_id)

        if not model_path.exists():
            model = AutoModelForSequenceClassification.from_pretrained(self.settings.toxicity_model_id)
            model.eval()
            sample = self._tokenizer(
                "örnek toksisite cümlesi",
                return_tensors="pt",
                truncation=True,
                padding="max_length",
                max_length=self.settings.toxicity_max_length,
            )
            dynamic_axes = {
                "input_ids": {0: "batch"},
                "attention_mask": {0: "batch"},
                "logits": {0: "batch"},
            }
            input_names = ["input_ids", "attention_mask"]
            args = (
                sample["input_ids"],
                sample["attention_mask"],
            )
            if "token_type_ids" in sample:
                input_names.append("token_type_ids")
                dynamic_axes["token_type_ids"] = {0: "batch"}
                args = (
                    sample["input_ids"],
                    sample["attention_mask"],
                    sample["token_type_ids"],
                )
            torch.onnx.export(
                model,
                args,
                os.fspath(model_path),
                input_names=input_names,
                output_names=["logits"],
                dynamic_axes=dynamic_axes,
                opset_version=17,
            )

        session_options = ort.SessionOptions()
        session_options.intra_op_num_threads = 1
        session_options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            os.fspath(model_path),
            sess_options=session_options,
            providers=["CPUExecutionProvider"],
        )
        self._input_names = tuple(input_meta.name for input_meta in self._session.get_inputs())

class HandoffService:
    def __init__(
        self,
        settings: Settings | None = None,
        toxicity_classifier: TurkishToxicityClassifier | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.toxicity_classifier = toxicity_classifier or TurkishToxicityClassifier(self.settings)

    def evaluate(self, transcript: str | None = None) -> HandoffDecision:
        normalized = self._normalize(transcript)
        if not normalized:
            return HandoffDecision(False, None)

        toxicity = self.toxicity_classifier.classify(transcript or "")
        if toxicity and toxicity.label == "toxic" and toxicity.score >= self.settings.toxicity_trigger_score:
            return HandoffDecision(
                True,
                "Toxic language detected",
                intent_severity_multiplier=self.settings.toxicity_intent_severity_multiplier,
                toxicity_label=toxicity.label,
                toxicity_score=toxicity.score,
            )

        if self._has_escalation_intent(normalized):
            return HandoffDecision(True, "Customer requested human escalation")
        return HandoffDecision(
            False,
            None,
            toxicity_label=toxicity.label if toxicity else None,
            toxicity_score=toxicity.score if toxicity else None,
        )

    def _has_escalation_intent(self, normalized: str) -> bool:
        if any(signal in normalized for signal in self._escalation_signals()):
            return True
        representative_terms = (
            "temsilci",
            "musteri temsilci",
            "canli temsilci",
            "operator",
            "yetkili",
            "amir",
            "yonetici",
            "insan",
            "canli destek",
        )
        transfer_terms = ("bag", "aktar", "devret")
        if any(term in normalized for term in representative_terms) and any(term in normalized for term in transfer_terms):
            return True
        return False

    def _escalation_signals(self) -> tuple[str, ...]:
        return (
            "ustune bagla",
            "hemen ustune bagla",
            "beni ustune bagla",
            "temsilciye bagla",
            "temsilciye baglan",
            "musteri temsilcisine bagla",
            "musteri temsilcisine baglan",
            "canli temsilciye bagla",
            "canli temsilciye baglan",
            "canliya bagla",
            "canliya baglan",
            "operatore bagla",
            "operatora bagla",
            "operatore baglan",
            "operatora baglan",
            "yetkiliye bagla",
            "yetkiliye baglan",
            "amire bagla",
            "amire baglan",
            "yoneticine bagla",
            "yoneticine baglan",
            "insana bagla",
            "insanla konusmak istiyorum",
            "biriyle konusmak istiyorum",
            "canli destek istiyorum",
            "beni aktar",
            "aktar beni",
            "aktar artik",
            "hemen aktar",
            "beni temsilciye aktar",
            "beni canliya aktar",
            "beni yetkiliye aktar",
            "beni musteri temsilcisine aktar",
        )

    def _normalize(self, transcript: str | None) -> str:
        if not transcript:
            return ""
        lowered = (
            transcript.lower()
            .replace("ç", "c")
            .replace("ğ", "g")
            .replace("ı", "i")
            .replace("ö", "o")
            .replace("ş", "s")
            .replace("ü", "u")
        )
        return "".join(
            character
            for character in unicodedata.normalize("NFKD", lowered)
            if not unicodedata.combining(character)
        )


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exp = np.exp(shifted)
    return exp / np.sum(exp)
