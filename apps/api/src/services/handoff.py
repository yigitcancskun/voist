from dataclasses import dataclass

from src.models.call import CallSession
from src.services.runtime_settings import RuntimeSettingsCache


@dataclass(slots=True)
class HandoffDecision:
    triggered: bool
    risk_score: float
    emotion_risk: float
    stt_risk: float
    error_risk: float
    intent_severity: float
    reason: str | None = None


class HandoffService:
    def __init__(self, settings_cache: RuntimeSettingsCache) -> None:
        self.settings_cache = settings_cache

    def evaluate(
        self,
        session: CallSession,
        stt_confidence: float | None,
        transcript: str | None = None,
    ) -> HandoffDecision:
        emotion_score = max(0, min(100, int(session.emotion_score or 50)))
        consecutive_system_errors = max(0, session.consecutive_system_errors or 0)
        normalized_transcript = self._normalize(transcript)
        verbal_emotion_boost = self._verbal_emotion_boost(normalized_transcript)
        emotion_risk = min(100.0, (100 - emotion_score) + verbal_emotion_boost)
        stt_risk = 100 * (1 - stt_confidence) if stt_confidence is not None else 0.0
        error_risk = consecutive_system_errors * 25
        intent_severity = self._intent_severity(normalized_transcript)
        risk_score = (
            (0.4 * emotion_risk)
            + (0.3 * stt_risk)
            + (0.3 * error_risk)
        ) * intent_severity
        if intent_severity >= 2.0:
            risk_score = max(risk_score, 85.0)

        reasons: list[str] = []
        if emotion_risk > 35:
            reasons.append("High emotion risk")
        if verbal_emotion_boost >= 15:
            reasons.append("Verbal escalation detected")
        if stt_risk > 25:
            reasons.append("Low STT confidence")
        if error_risk >= 25:
            reasons.append("Consecutive system errors")
        if intent_severity >= 2.0:
            reasons.append("Customer requested human escalation")
        elif intent_severity > 1.0:
            reasons.append("Critical fraud intent")

        if risk_score >= 75:
            return HandoffDecision(
                True,
                risk_score,
                emotion_risk,
                stt_risk,
                error_risk,
                intent_severity,
                ", ".join(reasons) or "Risk threshold crossed",
            )
        return HandoffDecision(
            False,
            risk_score,
            emotion_risk,
            stt_risk,
            error_risk,
            intent_severity,
        )

    def _intent_severity(self, normalized: str | None) -> float:
        if not normalized:
            return 1.0

        strong_signals = (
            "fraud",
            "dolandir",
            "supheli islem",
            "supheli cekim",
            "supheli harcama",
            "calindi",
            "calinti",
            "kartim calindi",
            "kart calindi",
            "hesabim calindi",
            "izinsiz islem",
            "iznim disi",
        )
        early_fraud_signals = (
            "suphe",
            "suph",
            "dolan",
            "calin",
            "cali",
            "cal",
            "hack",
            "izinsiz",
            "blok",
            "kartim ca",
            "kart ca",
        )
        weak_risk_signals = (
            "kartim",
            "kart",
            "hesabim",
            "hesap",
            "sifre",
            "parola",
            "guvenlik",
            "acil",
        )
        escalation_signals = (
            "ustune bagla",
            "hemen ustune bagla",
            "bana birini bagla",
            "beni birine bagla",
            "temsilciye bagla",
            "musteri temsilcisine bagla",
            "canli temsilciye bagla",
            "operatore bagla",
            "operatora bagla",
            "yoneticine bagla",
            "yetkiliye bagla",
            "amire bagla",
            "insana bagla",
            "insanla konusmak istiyorum",
            "biriyle konusmak istiyorum",
            "canli destek istiyorum",
            "canli destege bagla",
            "beni aktar",
            "aktarin",
            "aktar beni",
            "aktar artik",
            "hemen aktar",
        )

        if any(signal in normalized for signal in escalation_signals):
            return 2.25
        if any(signal in normalized for signal in strong_signals):
            return 1.5
        if any(signal in normalized for signal in early_fraud_signals):
            return 1.35
        if any(signal in normalized for signal in weak_risk_signals):
            return 1.2
        return 1.0

    def _verbal_emotion_boost(self, normalized: str | None) -> float:
        if not normalized:
            return 0.0

        strong_signals = (
            "sinirlendirme",
            "hemen ustune bagla",
            "hemen bagla",
            "ustune bagla",
            "temsilciye bagla",
            "yoneticine bagla",
            "duzgun konus",
            "dogru durust konus",
            "beni cildirtma",
            "beni dellendirme",
            "rezalet",
            "sacmalama",
        )
        medium_signals = (
            "sinir",
            "bagla",
            "bekletme",
            "hemen",
            "acil",
            "yeter",
            "biktim",
            "sikayet",
        )

        boost = 0.0
        for signal in strong_signals:
            if signal in normalized:
                boost += 18.0
        for signal in medium_signals:
            if signal in normalized:
                boost += 6.0
        return min(45.0, boost)

    def _normalize(self, transcript: str | None) -> str:
        if not transcript:
            return ""
        return (
            transcript.lower()
            .replace("ç", "c")
            .replace("ğ", "g")
            .replace("ı", "i")
            .replace("ö", "o")
            .replace("ş", "s")
            .replace("ü", "u")
        )
