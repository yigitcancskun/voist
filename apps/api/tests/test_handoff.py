from src.core.config import Settings
from src.services.handoff import HandoffService, ToxicityResult


class FakeToxicityClassifier:
    def __init__(self, result: ToxicityResult | None = None) -> None:
        self.result = result

    def classify(self, text: str) -> ToxicityResult | None:
        return self.result


def test_handoff_triggers_for_direct_human_escalation():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    decision = service.evaluate("Beni hemen müşteri temsilcisine bağla")

    assert decision.triggered is True
    assert decision.reason == "Customer requested human escalation"


def test_handoff_stays_closed_for_regular_support_request():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    decision = service.evaluate("Mobil bankacılığa giremiyorum")

    assert decision.triggered is False
    assert decision.reason is None


def test_handoff_matches_escalation_variants():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    for transcript in (
        "Canlı destek istiyorum hemen aktar",
        "İnsanla konuşmak istiyorum",
        "Beni operatöre bağla",
    ):
        decision = service.evaluate(transcript)
        assert decision.triggered is True


def test_handoff_triggers_for_toxic_language_before_llm_route():
    service = HandoffService(
        Settings(toxicity_trigger_score=0.85, toxicity_intent_severity_multiplier=3.0),
        toxicity_classifier=FakeToxicityClassifier(ToxicityResult(label="toxic", score=0.97)),
    )

    decision = service.evaluate("sen ne bicim salaksin")

    assert decision.triggered is True
    assert decision.reason == "Toxic language detected"
    assert decision.intent_severity_multiplier == 3.0
    assert decision.toxicity_label == "toxic"
    assert decision.toxicity_score == 0.97
