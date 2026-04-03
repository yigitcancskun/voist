from src.core.config import Settings
from src.models.call import CallSession
from src.services.handoff import HandoffService
from src.services.runtime_settings import HandoffSettingsSnapshot, RuntimeSettingsCache


def test_handoff_triggers_on_negative_delta_and_low_confidence():
    session = CallSession(latest_emotion_delta=-4, consecutive_system_errors=1)
    cache = RuntimeSettingsCache(Settings())
    cache.set_handoff(HandoffSettingsSnapshot(
        stt_confidence_weight=0.3,
        emotion_delta_threshold=15,
        max_sequential_errors=2,
    ))
    service = HandoffService(cache)

    decision = service.evaluate(session, 0.4)

    assert decision.triggered is True
    assert "Dusuk STT guveni" in decision.reason
