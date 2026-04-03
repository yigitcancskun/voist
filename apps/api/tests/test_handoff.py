from src.core.config import Settings
from src.models.call import CallSession
from src.services.handoff import HandoffService


def test_handoff_triggers_on_negative_delta_and_low_confidence():
    session = CallSession(latest_emotion_delta=-4, consecutive_system_errors=1)
    service = HandoffService(
        Settings(
            handoff_base_threshold=15,
            handoff_anger_weight=20,
            handoff_error_weight=8,
            handoff_stt_confidence_floor=0.7,
        )
    )

    decision = service.evaluate(session, 0.4)

    assert decision.triggered is True
    assert "Dusuk STT guveni" in decision.reason

