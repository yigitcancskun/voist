from dataclasses import dataclass

import numpy as np
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings
from src.models.call import CallSession, SystemEvent
from src.models.dataset import DpoCandidate
from src.models.evaluation import JudgeEvaluation
from src.models.enums import EventType, SessionState
from src.models.review import OperatorReview


@dataclass(slots=True)
class BalancedAccuracySummary:
    score: float
    variance: float
    lower_bound: float
    upper_bound: float


class MetricsService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def evaluate_judge_variance(self, y_true: list[int], y_pred: list[int]) -> BalancedAccuracySummary | None:
        if not y_true or not y_pred or len(y_true) != len(y_pred):
            return None

        base_score = self._balanced_accuracy_score(y_true, y_pred)
        rng = np.random.default_rng(seed=42)
        bootstrapped: list[float] = []
        y_true_arr = np.array(y_true)
        y_pred_arr = np.array(y_pred)

        for _ in range(self.settings.bootstrap_iterations):
            indices = rng.integers(0, len(y_true_arr), len(y_true_arr))
            score = self._balanced_accuracy_score(y_true_arr[indices].tolist(), y_pred_arr[indices].tolist())
            bootstrapped.append(float(score))

        percentiles = np.percentile(np.array(bootstrapped), [2.5, 97.5])
        return BalancedAccuracySummary(
            score=float(base_score),
            variance=float(np.var(bootstrapped)),
            lower_bound=float(percentiles[0]),
            upper_bound=float(percentiles[1]),
        )

    def _balanced_accuracy_score(self, y_true: list[int], y_pred: list[int]) -> float:
        recalls: list[float] = []
        for label in sorted(set(y_true)):
            positives = [index for index, value in enumerate(y_true) if value == label]
            if not positives:
                continue
            hits = sum(1 for index in positives if y_pred[index] == label)
            recalls.append(hits / len(positives))
        if not recalls:
            return 0.0
        return float(sum(recalls) / len(recalls))

    async def record_operator_review(
        self,
        db: AsyncSession,
        candidate: DpoCandidate,
        action: str,
        operator_label: int,
    ) -> BalancedAccuracySummary | None:
        evaluation = await db.scalar(
            select(JudgeEvaluation).where(JudgeEvaluation.session_id == candidate.session_id)
        )
        judge_prediction = 1 if evaluation and evaluation.score >= 7 else 0 if evaluation else None
        review = await db.scalar(
            select(OperatorReview).where(OperatorReview.session_id == candidate.session_id)
        )
        if review is None:
            review = OperatorReview(
                session_id=candidate.session_id,
                candidate_id=candidate.id,
                action=action,
                operator_label=operator_label,
                judge_prediction=judge_prediction,
            )
            db.add(review)
        else:
            review.candidate_id = candidate.id
            review.action = action
            review.operator_label = operator_label
            review.judge_prediction = judge_prediction

        await db.flush()
        summary = await self.compute_balanced_accuracy_summary(db)
        if evaluation is not None:
            evaluation.balanced_accuracy = summary.score if summary else None
            evaluation.variance_summary = {
                "score": summary.score,
                "variance": summary.variance,
                "lower_bound": summary.lower_bound,
                "upper_bound": summary.upper_bound,
            } if summary else None
        return summary

    async def compute_balanced_accuracy_summary(self, db: AsyncSession) -> BalancedAccuracySummary | None:
        rows = await db.execute(
            select(OperatorReview.operator_label, OperatorReview.judge_prediction).where(
                OperatorReview.judge_prediction.is_not(None)
            )
        )
        pairs = rows.all()
        if not pairs:
            return None
        y_true = [int(row.operator_label) for row in pairs]
        y_pred = [int(row.judge_prediction) for row in pairs]
        return self.evaluate_judge_variance(y_true, y_pred)

    async def aggregate_stats(self, db: AsyncSession) -> dict:
        totals = await db.execute(
            select(
                func.count(CallSession.id),
                func.avg(
                    case((CallSession.state == SessionState.HANDOFF_TRIGGERED, 1.0), else_=0.0)
                ),
                func.sum(case((CallSession.state == SessionState.LIVE, 1), else_=0)),
            )
        )
        total_sessions, handoff_rate, active_sessions = totals.one()

        latency_rows = await db.execute(
            select(func.avg(SystemEvent.latency_ms)).where(SystemEvent.event_type == EventType.TOKEN)
        )
        avg_latency = latency_rows.scalar_one()

        judge_rows = await db.execute(
            select(func.avg(JudgeEvaluation.score))
        )
        judge_score_mean = judge_rows.scalar_one()
        balanced_accuracy = await self.compute_balanced_accuracy_summary(db)

        return {
            "balanced_accuracy": balanced_accuracy.score if balanced_accuracy is not None else None,
            "average_latency_ms": float(avg_latency) if avg_latency is not None else None,
            "handoff_rate": float(handoff_rate or 0.0),
            "judge_score_mean": float(judge_score_mean) if judge_score_mean is not None else None,
            "active_sessions": int(active_sessions or 0),
            "total_sessions": int(total_sessions or 0),
        }
