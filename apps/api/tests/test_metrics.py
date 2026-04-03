from src.core.config import Settings
from src.services.metrics import MetricsService


def test_balanced_accuracy_summary_is_returned():
    service = MetricsService(Settings(bootstrap_iterations=20))

    summary = service.evaluate_judge_variance([1, 1, 0, 0], [1, 0, 0, 0])

    assert summary is not None
    assert 0 <= summary.score <= 1
    assert summary.variance >= 0

