from pydantic import BaseModel


class MetricsStatsResponse(BaseModel):
    balanced_accuracy: float | None
    average_latency_ms: float | None
    handoff_rate: float
    judge_score_mean: float | None
    active_sessions: int

