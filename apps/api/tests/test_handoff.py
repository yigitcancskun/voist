from src.models.call import CallSession
from src.services.handoff import HandoffService
from src.services.runtime_settings import HandoffSettingsSnapshot, RuntimeSettingsCache
from src.core.config import Settings


def test_handoff_triggers_when_weighted_risk_crosses_threshold():
    session = CallSession(emotion_score=20, consecutive_system_errors=1)
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=15,
        max_sequential_errors=2,
    ))
    service = HandoffService(cache)

    decision = service.evaluate(session, 0.4, "Kartım çalındı, acil yardım edin")

    assert decision.triggered is True
    assert decision.risk_score >= 75
    assert "Critical fraud intent" in decision.reason


def test_handoff_stays_open_below_threshold_for_standard_intent():
    session = CallSession(emotion_score=68, consecutive_system_errors=0)
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=15,
        max_sequential_errors=2,
    ))
    service = HandoffService(cache)

    decision = service.evaluate(session, 0.92, "Mobil bankacılığa giremiyorum")

    assert decision.triggered is False
    assert decision.risk_score < 75


def test_partial_fraud_phrase_raises_intent_severity_early():
    session = CallSession(emotion_score=55, consecutive_system_errors=0)
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=15,
        max_sequential_errors=2,
    ))
    service = HandoffService(cache)

    decision = service.evaluate(session, None, "Kartım çal")

    assert decision.intent_severity >= 1.35
    assert decision.risk_score > 18
