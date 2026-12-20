import pytest

from sydrel.performance.evaluator import evaluate_performance


def test_partial_probabilities_preserve_label_alignment():
    report = evaluate_performance(
        y_pred=[1, 0, 0],
        y_true=[1, 0, 0],
        y_prob=[0.9, None, 0.2],
    )

    assert report.labeled_count == 3
    assert report.metrics["accuracy"] == 1.0
    assert report.calibration_metrics["brier_score"] == pytest.approx(0.025)


def test_all_missing_probabilities_skip_calibration():
    report = evaluate_performance(
        y_pred=[1, 0],
        y_true=[1, 0],
        y_prob=[None, None],
    )

    assert report.labeled_count == 2
    assert report.calibration_metrics == {}
