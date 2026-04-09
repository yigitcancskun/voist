from __future__ import annotations

from collections import Counter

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

        match_count = 0
        decision_pairs: Counter[str] = Counter()
        topic_match_count = 0
        handoff_flip_count = 0

        for case in cases:
            prediction = self.handoff_service.evaluate(case.prompt)
            matched = prediction.decision == case.decision
            if matched:
                match_count += 1
            if prediction.topic == case.topic:
                topic_match_count += 1
            if prediction.decision != case.decision:
                handoff_flip_count += 1
            decision_pairs[f"{case.decision}->{prediction.decision}"] += 1

            db.add(
                EvaluationRunItem(
                    evaluation_run_id=evaluation_run.id,
                    case_id=case.id,
                    expected_decision=case.decision,
                    predicted_decision=prediction.decision,
                    expected_topic=case.topic,
                    predicted_topic=prediction.topic,
                    matched=matched,
                    details_json={
                        "recorded_summary_reason": case.assessments[0].summary_reason if case.assessments else "",
                        "predicted_summary_reason": prediction.summary_reason,
                        "predicted_topic": prediction.topic,
                        "predicted_risk_labels": prediction.risk_labels,
                        "predicted_triggered_rules": prediction.triggered_rules,
                        "quality_risk": prediction.quality_risk.level,
                        "policy_risk": prediction.policy_risk.level,
                        "uncertainty_risk": prediction.uncertainty_risk.level,
                    },
                )
            )

        case_count = len(cases)
        evaluation_run.case_count = case_count
        evaluation_run.match_count = match_count
        evaluation_run.accuracy = (match_count / case_count) if case_count else 0.0
        evaluation_run.summary_json = {
            "decision_pairs": dict(decision_pairs),
            "topic_accuracy": (topic_match_count / case_count) if case_count else 0.0,
            "topic_match_count": topic_match_count,
            "handoff_flip_count": handoff_flip_count,
        }
        await db.commit()

        refreshed_run = await db.get(EvaluationRun, evaluation_run.id)
        assert refreshed_run is not None
        return refreshed_run
