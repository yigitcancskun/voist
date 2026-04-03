from dataclasses import dataclass

from src.core.config import Settings
from src.models.call import CallSession


@dataclass(slots=True)
class HandoffDecision:
    triggered: bool
    risk_score: float
    reason: str | None = None


class HandoffService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def evaluate(self, session: CallSession, stt_confidence: float | None) -> HandoffDecision:
        anger_component = max(0, -session.latest_emotion_delta) * self.settings.handoff_anger_weight / 10
        error_component = session.consecutive_system_errors * self.settings.handoff_error_weight
        low_confidence_component = 0.0
        reasons: list[str] = []

        if stt_confidence is not None and stt_confidence < self.settings.handoff_stt_confidence_floor:
            session.low_confidence_stt_count += 1
            low_confidence_component = (self.settings.handoff_stt_confidence_floor - stt_confidence) * 100
            reasons.append("Dusuk STT guveni")

        if anger_component:
            reasons.append("Negatif duygu trendi")
        if error_component:
            reasons.append("Ardisik sistem hatalari")

        risk_score = anger_component + error_component + low_confidence_component
        if risk_score >= self.settings.handoff_base_threshold:
            return HandoffDecision(True, risk_score, ", ".join(reasons) or "Dinamik esik asildi")
        return HandoffDecision(False, risk_score)

