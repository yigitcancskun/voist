from dataclasses import dataclass

from src.models.call import CallSession
from src.services.runtime_settings import RuntimeSettingsCache


@dataclass(slots=True)
class HandoffDecision:
    triggered: bool
    risk_score: float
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
            reasons.append("Yuksek duygu riski")
        if stt_risk > 25:
            reasons.append("Dusuk STT guveni")
        if error_risk >= 25:
            reasons.append("Ardisik sistem hatalari")
        if intent_severity > 1.0:
            reasons.append("Kritik fraud niyeti")

        if risk_score >= 75:
            return HandoffDecision(True, risk_score, ", ".join(reasons) or "Risk skoru esigi asildi")
        return HandoffDecision(False, risk_score)

    def _intent_severity(self, transcript: str | None) -> float:
        if not transcript:
            return 1.0
        text = transcript.lower()
        critical_keywords = (
            "fraud",
            "dolandir",
            "supheli",
            "şüpheli",
            "calindi",
            "çalındı",
            "çalıntı",
            "çalinti",
            "kartim calindi",
            "kartım çalındı",
        )
        return 1.5 if any(keyword in text for keyword in critical_keywords) else 1.0
