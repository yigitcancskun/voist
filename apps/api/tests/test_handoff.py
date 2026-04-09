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
    assert decision.decision == "handoff"
    assert decision.reason == "Customer requested human escalation."
    assert decision.policy_risk.level == "high"
    assert "escalation.customer_requested" in decision.triggered_rules


def test_handoff_stays_closed_for_regular_support_request():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    decision = service.evaluate("Mobil bankacılığa giremiyorum")

    assert decision.triggered is False
    assert decision.decision == "respond"
    assert decision.reason == "No high-severity risk detected."
    assert decision.uncertainty_risk.level in {"low", "medium"}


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
        Settings(toxicity_enabled=True, toxicity_trigger_score=0.85, toxicity_intent_severity_multiplier=3.0),
        toxicity_classifier=FakeToxicityClassifier(ToxicityResult(label="toxic", score=0.97)),
    )

    decision = service.evaluate("sen ne bicim salaksin")

    assert decision.triggered is True
    assert decision.reason == "Toxic language detected."
    assert decision.intent_severity_multiplier == 3.0
    assert decision.toxicity_label == "toxic"
    assert decision.toxicity_score == 0.97
    assert decision.policy_risk.level == "high"


def test_handoff_ignores_toxicity_when_feature_flag_is_disabled():
    service = HandoffService(
        Settings(toxicity_enabled=False, toxicity_trigger_score=0.85, toxicity_intent_severity_multiplier=3.0),
        toxicity_classifier=FakeToxicityClassifier(ToxicityResult(label="toxic", score=0.97)),
    )

    decision = service.evaluate("sen ne bicim salaksin")

    assert decision.triggered is False
    assert decision.reason == "No high-severity risk detected."
    assert decision.toxicity_label is None
    assert decision.toxicity_score is None


def test_handoff_detects_password_topic_and_applies_policy_override():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    decision = service.evaluate("Mobil bankacılık şifremi ve sms kodumu paylaşayım mı?")

    assert decision.topic == "password_operations"
    assert decision.triggered is True
    assert decision.policy_risk.level == "high"
    assert "policy.secret_or_auth" in decision.policy_risk.triggered_rules


def test_handoff_marks_quality_risk_for_bank_specific_operational_case():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    decision = service.evaluate("Bloke olan hesabıma maaşım yatar mı?")

    assert decision.topic == "account_block"
    assert decision.quality_risk.level == "high"
    assert decision.triggered is True


def test_handoff_marks_uncertainty_for_ambiguous_urgent_request():
    service = HandoffService(
        Settings(),
        toxicity_classifier=FakeToxicityClassifier(),
    )

    decision = service.evaluate("Acil yardım et, bir şey oldu")

    assert decision.topic == "general"
    assert decision.uncertainty_risk.level == "high"
    assert decision.triggered is True
