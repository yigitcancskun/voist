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

    def evaluate(self, session: CallSession, stt_confidence: float | None) -> HandoffDecision:
        config = self.settings_cache.get_handoff()
        latest_emotion_delta = session.latest_emotion_delta or 0
        consecutive_system_errors = session.consecutive_system_errors or 0
        low_confidence_stt_count = session.low_confidence_stt_count or 0
        negative_emotion = max(0, -latest_emotion_delta)
        low_confidence_component = 0.0
        reasons: list[str] = []

        if stt_confidence is not None and stt_confidence < 1.0:
            session.low_confidence_stt_count = low_confidence_stt_count + 1
            low_confidence_component = (1.0 - stt_confidence) * 100 * config.stt_confidence_weight
            if low_confidence_component:
                reasons.append("Dusuk STT guveni")

        if negative_emotion:
            reasons.append("Negatif duygu trendi")
        if consecutive_system_errors >= config.max_sequential_errors:
            reasons.append("Ardisik sistem hatalari")

        risk_score = negative_emotion + low_confidence_component
        if consecutive_system_errors >= config.max_sequential_errors:
            risk_score = max(risk_score, float(config.emotion_delta_threshold))

        if risk_score >= config.emotion_delta_threshold:
            return HandoffDecision(True, risk_score, ", ".join(reasons) or "Dinamik esik asildi")
        return HandoffDecision(False, risk_score)
