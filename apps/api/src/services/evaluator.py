from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.decision import DecisionCase, EvaluationRun, EvaluationRunItem
from src.services.handoff import HandoffService


class EvaluationService:
    def __init__(self, handoff_service: HandoffService) -> None:
        self.handoff_service = handoff_service

    async def create_replay_run(
        self,
        db: AsyncSession,
        *,
        created_by: str = "",
        approved: str | None = None,
        topics: list[str] | None = None,
        limit: int = 50,
    ) -> EvaluationRun:
        query = (
            select(DecisionCase)
            .options(selectinload(DecisionCase.assessments))
            .order_by(DecisionCase.created_at.desc())
            .limit(max(1, min(limit, 500)))
        )
        if approved:
            query = query.where(DecisionCase.approved == approved)
        if topics:
            query = query.where(DecisionCase.topic.in_(topics))

        result = await db.execute(query)
        cases = list(result.scalars().all())

        evaluation_run = EvaluationRun(
            kind="replay",
            created_by=created_by,
            filters_json={"approved": approved, "topics": topics or [], "limit": limit},
            case_count=0,
            match_count=0,
            accuracy=0.0,
            summary_json={},
        )
        db.add(evaluation_run)
        await db.flush()

        routing_match_count = 0
        decision_pairs: Counter[str] = Counter()
        topic_match_count = 0
        handoff_flip_count = 0
        answer_quality_scores: list[float] = []
        risk_score_match_count = 0
        risk_score_total_count = 0
        risk_score_abs_error_total = 0

        for case in cases:
            prediction = self.handoff_service.evaluate(case.prompt)
            routing_matched = prediction.decision == case.decision
            if routing_matched:
                routing_match_count += 1
            if prediction.topic == case.topic:
                topic_match_count += 1
            if prediction.decision != case.decision:
                handoff_flip_count += 1
            decision_pairs[f"{case.decision}->{prediction.decision}"] += 1

            assessment = _latest_assessment(case.assessments)
            predicted_scores = {
                "quality": _risk_level_to_score(prediction.quality_risk.level),
                "policy": _risk_level_to_score(prediction.policy_risk.level),
                "uncertainty": _risk_level_to_score(prediction.uncertainty_risk.level),
            }
            expected_scores = {
                "quality": _extract_expected_score(assessment, "quality"),
                "policy": _extract_expected_score(assessment, "policy"),
                "uncertainty": _extract_expected_score(assessment, "uncertainty"),
            }
            risk_score_matches: dict[str, bool | None] = {}
            risk_score_deltas: dict[str, int | None] = {}
            for key, expected_score in expected_scores.items():
                predicted_score = predicted_scores[key]
                if expected_score is None:
                    risk_score_matches[key] = None
                    risk_score_deltas[key] = None
                    continue
                matched = predicted_score == expected_score
                delta = abs(predicted_score - expected_score)
                risk_score_matches[key] = matched
                risk_score_deltas[key] = delta
                risk_score_total_count += 1
                risk_score_abs_error_total += delta
                if matched:
                    risk_score_match_count += 1

            answer_quality_score = _answer_quality_score(case.response, case.expected_response)
            if answer_quality_score is not None:
                answer_quality_scores.append(answer_quality_score)

            db.add(
                EvaluationRunItem(
                    evaluation_run_id=evaluation_run.id,
                    case_id=case.id,
                    expected_decision=case.decision,
                    predicted_decision=prediction.decision,
                    expected_topic=case.topic,
                    predicted_topic=prediction.topic,
                    matched=routing_matched,
                    details_json={
                        "recorded_summary_reason": case.assessments[0].summary_reason if case.assessments else "",
                        "predicted_summary_reason": prediction.summary_reason,
                        "predicted_topic": prediction.topic,
                        "predicted_risk_labels": prediction.risk_labels,
                        "predicted_triggered_rules": prediction.triggered_rules,
                        "quality_risk": prediction.quality_risk.level,
                        "policy_risk": prediction.policy_risk.level,
                        "uncertainty_risk": prediction.uncertainty_risk.level,
                        "routing_matched": routing_matched,
                        "answer_quality_score": answer_quality_score,
                        "answer_quality_label": _answer_quality_label(answer_quality_score),
                        "expected_answer": case.expected_response,
                        "recorded_answer": case.response,
                        "expected_risk_scores": expected_scores,
                        "predicted_risk_scores": predicted_scores,
                        "risk_score_matches": risk_score_matches,
                        "risk_score_deltas": risk_score_deltas,
                    },
                )
            )

        case_count = len(cases)
        evaluation_run.case_count = case_count
        evaluation_run.match_count = routing_match_count
        evaluation_run.accuracy = (routing_match_count / case_count) if case_count else 0.0
        evaluation_run.summary_json = {
            "routing_accuracy": (routing_match_count / case_count) if case_count else 0.0,
            "routing_match_count": routing_match_count,
            "decision_pairs": dict(decision_pairs),
            "topic_accuracy": (topic_match_count / case_count) if case_count else 0.0,
            "topic_match_count": topic_match_count,
            "handoff_flip_count": handoff_flip_count,
            "answer_quality_avg": (sum(answer_quality_scores) / len(answer_quality_scores)) if answer_quality_scores else None,
            "answer_quality_coverage": len(answer_quality_scores),
            "risk_score_accuracy": (risk_score_match_count / risk_score_total_count) if risk_score_total_count else None,
            "risk_score_coverage": risk_score_total_count,
            "risk_score_mean_abs_error": (risk_score_abs_error_total / risk_score_total_count) if risk_score_total_count else None,
        }
        await db.commit()

        refreshed_run = await db.get(EvaluationRun, evaluation_run.id)
        assert refreshed_run is not None
        return refreshed_run


def _latest_assessment(assessments):
    if not assessments:
        return None
    return max(
        assessments,
        key=lambda item: (
            item.created_at or 0,
            item.id or 0,
        ),
    )


def _risk_level_to_score(level: str | None) -> int:
    return {"low": 1, "medium": 2, "high": 3}.get(level or "low", 1)


def _extract_expected_score(assessment, kind: str) -> int | None:
    if assessment is None:
        return None
    raw_payload = assessment.raw_payload or {}
    raw_value = raw_payload.get(f"manual_{kind}_score")
    if isinstance(raw_value, (int, float)):
        value = int(raw_value)
        if 1 <= value <= 3:
            return value
    level = getattr(assessment, f"{kind}_risk", None)
    if level:
        return _risk_level_to_score(level)
    return None


def _answer_quality_score(recorded_answer: str, expected_answer: str) -> float | None:
    if not recorded_answer.strip() or not expected_answer.strip():
        return None
    recorded = _normalize_text(recorded_answer)
    expected = _normalize_text(expected_answer)
    if not recorded or not expected:
        return None
    sequence_ratio = SequenceMatcher(None, recorded, expected).ratio()
    recorded_tokens = set(recorded.split())
    expected_tokens = set(expected.split())
    token_overlap = (
        len(recorded_tokens & expected_tokens) / len(recorded_tokens | expected_tokens)
        if recorded_tokens or expected_tokens
        else 0.0
    )
    return round((sequence_ratio * 0.6) + (token_overlap * 0.4), 4)


def _answer_quality_label(score: float | None) -> str | None:
    if score is None:
        return None
    if score >= 0.85:
        return "high"
    if score >= 0.6:
        return "medium"
    return "low"


def _normalize_text(text: str) -> str:
    return " ".join(text.casefold().split())
