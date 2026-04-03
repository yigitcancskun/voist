from dataclasses import dataclass

import numpy as np
from sklearn.metrics import balanced_accuracy_score
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings
from src.models.call import CallSession
from src.models.evaluation import JudgeEvaluation
from src.models.enums import SessionState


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

        base_score = balanced_accuracy_score(y_true, y_pred)
        rng = np.random.default_rng(seed=42)
        bootstrapped: list[float] = []
        y_true_arr = np.array(y_true)
        y_pred_arr = np.array(y_pred)

        for _ in range(self.settings.bootstrap_iterations):
            indices = rng.integers(0, len(y_true_arr), len(y_true_arr))
            score = balanced_accuracy_score(y_true_arr[indices], y_pred_arr[indices])
            bootstrapped.append(float(score))

        percentiles = np.percentile(np.array(bootstrapped), [2.5, 97.5])
        return BalancedAccuracySummary(
            score=float(base_score),
            variance=float(np.var(bootstrapped)),
            lower_bound=float(percentiles[0]),
            upper_bound=float(percentiles[1]),
        )

    async def aggregate_stats(self, db: AsyncSession) -> dict:
        totals = await db.execute(
            select(
                func.count(CallSession.id),
                func.avg(CallSession.total_latency_ms),
                func.avg(
                    case((CallSession.state == SessionState.HANDOFF_TRIGGERED, 1.0), else_=0.0)
                ),
                func.sum(case((CallSession.state == SessionState.LIVE, 1), else_=0)),
            )
        )
        total_sessions, avg_latency, handoff_rate, active_sessions = totals.one()

        judge_rows = await db.execute(
            select(func.avg(JudgeEvaluation.score), func.avg(JudgeEvaluation.balanced_accuracy))
        )
        judge_score_mean, balanced_accuracy = judge_rows.one()

        return {
            "balanced_accuracy": float(balanced_accuracy) if balanced_accuracy is not None else None,
            "average_latency_ms": float(avg_latency) if avg_latency is not None else None,
            "handoff_rate": float(handoff_rate or 0.0),
            "judge_score_mean": float(judge_score_mean) if judge_score_mean is not None else None,
            "active_sessions": int(active_sessions or 0),
            "total_sessions": int(total_sessions or 0),
        }

