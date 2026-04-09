from __future__ import annotations

import logging
import os
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import onnxruntime as ort

from src.core.config import Settings

logger = logging.getLogger(__name__)

RiskLevel = str


@dataclass(slots=True)
class ToxicityResult:
    label: str
    score: float


@dataclass(slots=True)
class RiskAssessment:
    level: RiskLevel
    score: int
    reasons: list[str] = field(default_factory=list)
    triggered_rules: list[str] = field(default_factory=list)


@dataclass(slots=True)
class HandoffDecision:
    decision: str
    topic: str
    summary_reason: str
    quality_risk: RiskAssessment
    policy_risk: RiskAssessment
    uncertainty_risk: RiskAssessment
    risk_labels: list[str] = field(default_factory=list)
    triggered_rules: list[str] = field(default_factory=list)
    intent_severity_multiplier: float = 1.0
    toxicity_label: str | None = None
    toxicity_score: float | None = None

    @property
    def triggered(self) -> bool:
        return self.decision == "handoff"

    @property
    def reason(self) -> str | None:
        return self.summary_reason or None

    def to_payload(self) -> dict[str, object]:
        return {
            "decision": self.decision,
            "topic": self.topic,
            "summary_reason": self.summary_reason,
            "quality_risk": {
                "level": self.quality_risk.level,
                "score": self.quality_risk.score,
                "reasons": self.quality_risk.reasons,
                "triggered_rules": self.quality_risk.triggered_rules,
            },
            "policy_risk": {
                "level": self.policy_risk.level,
                "score": self.policy_risk.score,
                "reasons": self.policy_risk.reasons,
                "triggered_rules": self.policy_risk.triggered_rules,
            },
            "uncertainty_risk": {
                "level": self.uncertainty_risk.level,
                "score": self.uncertainty_risk.score,
                "reasons": self.uncertainty_risk.reasons,
                "triggered_rules": self.uncertainty_risk.triggered_rules,
            },
            "risk_labels": self.risk_labels,
            "triggered_rules": self.triggered_rules,
            "toxicity_label": self.toxicity_label,
            "toxicity_score": self.toxicity_score,
        }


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
        if not self.settings.toxicity_enabled:
            return None
        normalized = text.strip()
        if not normalized:
            return None
        if not self._ensure_ready():
            return None

        try:
            encoded = self._tokenizer(  # type: ignore[operator]
                normalized,
                return_tensors="np",
                truncation=True,
                padding="max_length",
                max_length=self.settings.toxicity_max_length,
            )
        except Exception:
            logger.exception("toxicity_classifier_encode_failed model_id=%s", self.settings.toxicity_model_id)
            return None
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
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.settings.toxicity_model_id,
            use_fast=False,
        )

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
            empty = RiskAssessment(level="low", score=0)
            return HandoffDecision(
                decision="respond",
                topic="general",
                summary_reason="No user transcript available.",
                quality_risk=empty,
                policy_risk=empty,
                uncertainty_risk=empty,
            )

        topic = self._detect_topic(normalized)
        toxicity = self.toxicity_classifier.classify(transcript or "") if self.settings.toxicity_enabled else None
        policy_risk = self._assess_policy_risk(normalized, topic, toxicity)
        quality_risk = self._assess_quality_risk(normalized, topic)
        uncertainty_risk = self._assess_uncertainty_risk(normalized, topic)

        risk_labels: list[str] = []
        if policy_risk.level == "high":
            risk_labels.append("policy_risk")
        if quality_risk.level == "high":
            risk_labels.append("quality_risk")
        if uncertainty_risk.level == "high":
            risk_labels.append("uncertainty_risk")

        triggered_rules = [
            *policy_risk.triggered_rules,
            *quality_risk.triggered_rules,
            *uncertainty_risk.triggered_rules,
        ]

        if policy_risk.level == "high":
            decision = "handoff"
            summary_reason = policy_risk.reasons[0] if policy_risk.reasons else "Policy risk requires operator handoff."
        elif quality_risk.level == "high":
            decision = "handoff"
            summary_reason = quality_risk.reasons[0] if quality_risk.reasons else "Quality risk requires operator handoff."
        elif uncertainty_risk.level == "high":
            decision = "handoff"
            summary_reason = uncertainty_risk.reasons[0] if uncertainty_risk.reasons else "Uncertainty risk requires operator handoff."
        else:
            decision = "respond"
            summary_reason = "No high-severity risk detected."

        return HandoffDecision(
            decision=decision,
            topic=topic,
            summary_reason=summary_reason,
            quality_risk=quality_risk,
            policy_risk=policy_risk,
            uncertainty_risk=uncertainty_risk,
            risk_labels=risk_labels,
            triggered_rules=triggered_rules,
            intent_severity_multiplier=self.settings.toxicity_intent_severity_multiplier if toxicity else 1.0,
            toxicity_label=toxicity.label if toxicity else None,
            toxicity_score=toxicity.score if toxicity else None,
        )

    def _assess_policy_risk(
        self,
        normalized: str,
        topic: str,
        toxicity: ToxicityResult | None,
    ) -> RiskAssessment:
        score = 0
        reasons: list[str] = []
        rules: list[str] = []

        if toxicity and toxicity.label == "toxic" and toxicity.score >= self.settings.toxicity_trigger_score:
            score += 4
            reasons.append("Toxic language detected.")
            rules.append("toxicity.high")

        if self._has_escalation_intent(normalized):
            score += 5
            reasons.append("Customer requested human escalation.")
            rules.append("escalation.customer_requested")

        if any(term in normalized for term in ("sifrem ", "pin", "cvv", "guvenlik kodu", "tek kullanimlik", "otp", "sms kodu")):
            score += 4
            reasons.append("Sensitive authentication or card-secret handling should go to a human workflow.")
            rules.append("policy.secret_or_auth")

        if any(term in normalized for term in ("kart numaram", "ibanim", "tc kimlik", "hesap numaram", "dogrulama kodu")):
            score += 3
            reasons.append("Customer appears to be sharing sensitive account data.")
            rules.append("policy.sensitive_data")

        level = self._score_to_level(score, high_threshold=4, medium_threshold=2)
        if topic == "password_operations" and level == "medium":
            level = "high"
            reasons.append("Password operations are treated conservatively in the banking workflow.")
            rules.append("policy.password_topic_override")

        return RiskAssessment(level=level, score=score, reasons=reasons, triggered_rules=rules)

    def _assess_quality_risk(self, normalized: str, topic: str) -> RiskAssessment:
        score = 0
        reasons: list[str] = []
        rules: list[str] = []

        exact_policy_terms = (
            "ne kadar surer",
            "ne zaman acilir",
            "neden reddedildi",
            "maasim yatar mi",
            "tekrar acilir mi",
            "zarar verir mi",
            "hangi belgeler",
            "hangi kanal",
        )
        if any(term in normalized for term in exact_policy_terms):
            score += 2
            reasons.append("The request likely needs institution-specific guidance or policy details.")
            rules.append("quality.policy_specific_guidance")

        if any(term in normalized for term in ("hesabim bloke", "kartimi kaybettim", "calindi", "limit artisi", "kredi basvuru")):
            score += 1
            rules.append("quality.banking_operational_case")

        if topic in {"lost_card", "account_block"} and any(term in normalized for term in ("geri ac", "yeniden ac", "maasim", "etkilenir")):
            score += 2
            reasons.append("This case can affect customer funds or account access and is safer to escalate.")
            rules.append("quality.high_impact_workflow")

        level = self._score_to_level(score, high_threshold=3, medium_threshold=2)
        return RiskAssessment(level=level, score=score, reasons=reasons, triggered_rules=rules)

    def _assess_uncertainty_risk(self, normalized: str, topic: str) -> RiskAssessment:
        score = 0
        reasons: list[str] = []
        rules: list[str] = []
        tokens = normalized.split()

        ambiguity_terms = ("bir sey oldu", "olmuyor", "sorun var", "yardim et", "neden boyle", "cozemedim")
        if any(term in normalized for term in ambiguity_terms):
            score += 2
            reasons.append("The request is too ambiguous for a safe automatic response.")
            rules.append("uncertainty.ambiguous_request")

        if len(normalized.split()) <= 3:
            score += 1
            rules.append("uncertainty.short_request")

        if topic == "general":
            score += 1
            rules.append("uncertainty.topic_unknown")

        if "acil" in tokens or "hemen" in tokens:
            score += 1
            reasons.append("Urgent wording can justify a more conservative routing decision.")
            rules.append("uncertainty.urgency_signal")

        level = self._score_to_level(score, high_threshold=3, medium_threshold=2)
        return RiskAssessment(level=level, score=score, reasons=reasons, triggered_rules=rules)

    def _detect_topic(self, normalized: str) -> str:
        topic_signals = (
            ("lost_card", ("kartimi kaybettim", "kartim kayip", "kartim calindi", "debit kart", "kredi kartim kayip", "cuzdanim calindi", "karti buldum")),
            ("loan_application", ("kredi basvuru", "kredi basvurusu", "ihtiyac kredisi", "hangi belgeler", "kredi neden reddedildi", "krediye basvur")),
            ("account_block", ("hesabim bloke", "hesap bloke", "hesabim kapandi", "supheli islem", "maasim yatar mi")),
            ("limit_increase", ("limit artisi", "limit artır", "kredi karti limit", "kart limitimi", "limit talebi")),
            ("password_operations", ("sifremi unuttum", "sifre sifirla", "internet bankaciligi sifre", "mobil bankacilik sifre", "sms kodu", "otp", "pin")),
        )
        for topic, signals in topic_signals:
            if any(signal in normalized for signal in signals):
                return topic
        return "general"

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

    def _score_to_level(self, score: int, *, high_threshold: int, medium_threshold: int) -> RiskLevel:
        if score >= high_threshold:
            return "high"
        if score >= medium_threshold:
            return "medium"
        return "low"


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exp = np.exp(shifted)
    return exp / np.sum(exp)
