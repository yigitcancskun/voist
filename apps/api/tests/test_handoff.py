from src.services.handoff import HandoffService


def test_handoff_triggers_for_direct_human_escalation():
    service = HandoffService()

    decision = service.evaluate("Beni hemen müşteri temsilcisine bağla")

    assert decision.triggered is True
    assert decision.reason == "Customer requested human escalation"


def test_handoff_stays_closed_for_regular_support_request():
    service = HandoffService()

    decision = service.evaluate("Mobil bankacılığa giremiyorum")

    assert decision.triggered is False
    assert decision.reason is None


def test_handoff_matches_escalation_variants():
    service = HandoffService()

    for transcript in (
        "Canlı destek istiyorum hemen aktar",
        "İnsanla konuşmak istiyorum",
        "Beni operatöre bağla",
    ):
        decision = service.evaluate(transcript)
        assert decision.triggered is True
