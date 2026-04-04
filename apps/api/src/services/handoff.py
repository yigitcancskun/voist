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
        emotion_risk = 100 - emotion_score
        stt_risk = 100 * (1 - stt_confidence) if stt_confidence is not None else 0.0
        error_risk = consecutive_system_errors * 25
        intent_severity = self._intent_severity(transcript)
        risk_score = (
            (0.4 * emotion_risk)
            + (0.3 * stt_risk)
            + (0.3 * error_risk)
        ) * intent_severity

        reasons: list[str] = []
        if emotion_risk > 35:
            reasons.append("High emotion risk")
        if stt_risk > 25:
            reasons.append("Low STT confidence")
        if error_risk >= 25:
            reasons.append("Consecutive system errors")
        if intent_severity > 1.0:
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

    def _intent_severity(self, transcript: str | None) -> float:
        if not transcript:
            return 1.0
        text = transcript.lower()
        normalized = (
            text.replace("ç", "c")
            .replace("ğ", "g")
            .replace("ı", "i")
            .replace("ö", "o")
            .replace("ş", "s")
            .replace("ü", "u")
        )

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

        if any(signal in normalized for signal in strong_signals):
            return 1.5
        if any(signal in normalized for signal in early_fraud_signals):
            return 1.35
        if any(signal in normalized for signal in weak_risk_signals):
            return 1.2
        return 1.0
