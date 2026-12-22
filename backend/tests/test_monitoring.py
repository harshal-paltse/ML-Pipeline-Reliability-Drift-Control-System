"""
Unit tests for the monitoring module.
Covers performance_monitor and drift_detector behaviour
with mocked database sessions and data.
"""

from unittest.mock import MagicMock, patch

import pytest

# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_log(prediction: str, actual=None, confidence: float = 0.85):
    """Build a minimal InferenceLog mock."""
    log = MagicMock()
    log.prediction = {"prediction": prediction, "actual": actual}
    log.confidence = confidence
    return log


# ── performance_monitor ────────────────────────────────────────────────────────


class TestMonitorModelPerformance:
    def _run(self, logs, task_type="classification"):
        from monitoring.performance_monitor import monitor_model_performance

        db = MagicMock()
        db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = logs
        return monitor_model_performance(model_id=1, db=db, task_type=task_type)

    def test_no_logs_returns_error(self):
        result = self._run([])
        assert "error" in result

    def test_confidence_metrics_always_present(self):
        logs = [_make_log("Approved", confidence=0.9), _make_log("Rejected", confidence=0.6)]
        result = self._run(logs)
        assert "avg_confidence" in result
        assert "low_confidence_ratio" in result
        assert result["total_predictions"] == 2

    def test_labeled_classification_metrics(self):
        logs = [
            _make_log("Approved", actual="Approved", confidence=0.92),
            _make_log("Rejected", actual="Rejected", confidence=0.78),
            _make_log("Approved", actual="Approved", confidence=0.88),
        ]
        result = self._run(logs)
        assert "accuracy" in result
        assert result["accuracy"] == pytest.approx(1.0)
        assert result["labeled_sample_size"] == 3

    def test_mixed_labeled_unlabeled_no_crash(self):
        """Unlabeled rows must not cause sklearn to crash."""
        logs = [
            _make_log("Approved", actual="Approved", confidence=0.9),
            _make_log("Approved", actual=None, confidence=0.7),  # no ground truth
            _make_log("Rejected", actual="Rejected", confidence=0.8),
        ]
        result = self._run(logs)
        assert "error" not in result
        assert result["labeled_sample_size"] == 2

    def test_fully_unlabeled_skips_supervised_metrics(self):
        logs = [_make_log("Approved", actual=None), _make_log("Rejected", actual=None)]
        result = self._run(logs)
        assert "accuracy" not in result
        assert result["labeled_sample_size"] == 0

    def test_low_confidence_ratio_calculation(self):
        logs = [
            _make_log("Approved", confidence=0.3),  # below 0.5
            _make_log("Approved", confidence=0.4),  # below 0.5
            _make_log("Rejected", confidence=0.9),
            _make_log("Rejected", confidence=0.8),
        ]
        result = self._run(logs)
        assert result["low_confidence_ratio"] == pytest.approx(0.5)


# ── drift_detector ────────────────────────────────────────────────────────────


class TestDetectDataDrift:
    @pytest.fixture
    def reference(self):
        import numpy as np
        import pandas as pd

        rng = np.random.default_rng(42)

        return pd.DataFrame(
            {
                "income": rng.normal(50000, 10000, 500),
                "credit_score": rng.normal(700, 50, 500),
                "category": rng.choice(["A", "B"], 500),
            }
        )

    def _run(self, reference, current):
        from monitoring.drift_detector import detect_data_drift

        with (
            patch(
                "monitoring.drift_detector.load_dataframe",
                side_effect=[reference, current],
            ),
            patch(
                "monitoring.drift_detector.run_evidently_drift",
                return_value={
                    "available": False,
                    "error": "Evidently unavailable",
                },
            ),
        ):
            return detect_data_drift()

    def test_native_fallback_healthy(self, reference):
        result = self._run(reference, reference.copy())

        assert result["available"] is True
        assert result["engine"] == "sydrel"
        assert result["drift_detected"] is False
        assert result["dataset_drift"] == 0.0
        assert result["decision_rule"] == "any_feature"

    def test_native_fallback_detects_drift(self, reference):
        current = reference.copy()
        current["income"] += 35000
        current["credit_score"] -= 150

        result = self._run(reference, current)

        assert result["available"] is True
        assert result["engine"] == "sydrel"
        assert result["drift_detected"] is True
        assert result["dataset_drift"] == pytest.approx(2 / 3)
        assert result["column_drift"]["income"]["drift_detected"]
        assert result["column_drift"]["credit_score"]["drift_detected"]

    @pytest.mark.parametrize(
        "scenario",
        [
            "empty",
            "small_current",
            "small_reference",
            "missing_feature",
            "non_finite",
            "invalid_numeric",
            "insufficient_feature_samples",
            "duplicate_columns",
        ],
    )
    def test_invalid_inputs_are_unknown(self, reference, scenario):
        current = reference.copy()

        if scenario == "empty":
            current = current.iloc[:0]
        elif scenario == "small_current":
            current = current.head(5)
        elif scenario == "small_reference":
            reference = reference.head(5)
        elif scenario == "missing_feature":
            current = current.drop(columns=["income"])
        elif scenario == "non_finite":
            current.loc[0, "income"] = float("inf")
        elif scenario == "invalid_numeric":
            current["income"] = "invalid"
        elif scenario == "insufficient_feature_samples":
            current.loc[5:, "income"] = float("nan")
        elif scenario == "duplicate_columns":
            current.columns = ["income", "income", "category"]

        result = self._run(reference, current)

        assert result["available"] is False
        assert result["drift_detected"] is None
        assert result["dataset_drift"] is None
        assert "error" in result

    def test_missing_dataset_returns_unknown(self, tmp_path):
        from monitoring.drift_detector import detect_data_drift

        result = detect_data_drift(
            reference_path=str(tmp_path / "missing-ref.csv"),
            current_path=str(tmp_path / "missing-cur.csv"),
        )

        assert result["available"] is False
        assert result["drift_detected"] is None
        assert result["dataset_drift"] is None
        assert "error" in result

    def test_native_failure_returns_unknown(self, reference):
        with patch(
            "monitoring.drift_detector.detect_drift",
            side_effect=RuntimeError("Simulated failure"),
        ):
            result = self._run(reference, reference.copy())

        assert result["available"] is False
        assert result["engine"] == "sydrel"
        assert result["drift_detected"] is None
        assert result["dataset_drift"] is None

    def test_target_column_is_excluded(self, reference):
        reference["target"] = 0
        current = reference.copy()
        current["target"] = 1

        result = self._run(reference, current)

        assert result["available"] is True
        assert result["drift_detected"] is False
        assert "target" not in result["column_drift"]

    def test_skipped_native_feature_returns_unknown(self, reference):
        from types import SimpleNamespace

        report = SimpleNamespace(
            features=[
                SimpleNamespace(
                    feature=column,
                    details={"skipped_reason": "insufficient_samples"},
                    sample_count=0,
                )
                for column in reference.columns
            ],
            warnings=[],
        )

        with patch(
            "monitoring.drift_detector.detect_drift",
            return_value=report,
        ):
            result = self._run(reference, reference.copy())

        assert result["available"] is False
        assert result["drift_detected"] is None
        assert result["dataset_drift"] is None


@pytest.mark.parametrize(
    "scenario,expected_error",
    [
        ("unsafe_current", "Unsafe numerical precision."),
        ("unsafe_reference", "Unsafe numerical precision."),
        ("unsafe_string", "Unsafe numerical precision."),
        ("categorical_mismatch", "Incompatible categorical feature types."),
        ("boolean_mismatch", "Incompatible categorical feature types."),
    ],
)
def test_schema_rejection_prevents_engine_execution(
    scenario,
    expected_error,
):
    import pandas as pd
    from monitoring.drift_detector import detect_data_drift

    reference = pd.DataFrame(
        {
            "income": list(range(100)),
            "category": ["1", "2"] * 50,
            "active": [True, False] * 50,
        }
    )

    current = reference.copy()

    if scenario == "unsafe_current":
        current["income"] = [2**53 + 1] * 100
    elif scenario == "unsafe_reference":
        reference["income"] = [2**53 + 1] * 100
    elif scenario == "unsafe_string":
        current["income"] = [str(2**53 + 1)] * 100
    elif scenario == "categorical_mismatch":
        current["category"] = [1, 2] * 50
    elif scenario == "boolean_mismatch":
        current["active"] = ["True", "False"] * 50

    with (
        patch(
            "monitoring.drift_detector.load_dataframe",
            side_effect=[reference, current],
        ),
        patch(
            "monitoring.drift_detector.run_evidently_drift",
        ) as optional_engine,
        patch(
            "monitoring.drift_detector.detect_drift",
        ) as native_engine,
    ):
        result = detect_data_drift()

        optional_engine.assert_not_called()
        native_engine.assert_not_called()

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["column_drift"] == {}
    assert result["error"] == expected_error


def test_native_wide_dataset_evaluates_all_features():
    import numpy as np
    import pandas as pd
    from monitoring.drift_detector import detect_data_drift

    rng = np.random.default_rng(42)

    reference = pd.DataFrame({f"feature_{index}": rng.normal(0, 1, 500) for index in range(26)})

    current = reference.copy()
    current["feature_25"] += 10

    with (
        patch(
            "monitoring.drift_detector.load_dataframe",
            side_effect=[reference, current],
        ),
        patch(
            "monitoring.drift_detector.run_evidently_drift",
        ) as optional_engine,
    ):
        result = detect_data_drift()

        optional_engine.assert_not_called()

    assert result["available"] is True
    assert result["engine"] == "sydrel"
    assert result["decision_rule"] == "any_feature"
    assert result["drift_detected"] is True

    assert set(result["column_drift"]) == set(reference.columns)
    assert len(result["column_drift"]) == 26

    assert result["column_drift"]["feature_25"]["drift_detected"]
    assert result["dataset_drift"] == pytest.approx(1 / 26)


def test_native_fallback_normalizes_compatible_schema():
    import pandas as pd
    from monitoring.drift_detector import detect_data_drift

    reference = pd.DataFrame(
        {
            "income": list(range(500)),
            "active": [True, False] * 250,
            "category": ["A", "B"] * 250,
        }
    )

    current = reference.copy()
    current["income"] = current["income"].astype(str)

    original_reference = reference.copy(deep=True)
    original_current = current.copy(deep=True)

    with (
        patch(
            "monitoring.drift_detector.load_dataframe",
            side_effect=[reference, current],
        ),
        patch(
            "monitoring.drift_detector.run_evidently_drift",
            return_value={
                "available": False,
                "error": "Evidently unavailable.",
            },
        ),
    ):
        result = detect_data_drift()

    assert result["available"] is True
    assert result["engine"] == "sydrel"
    assert result["drift_detected"] is False
    assert result["dataset_drift"] == 0.0

    assert set(result["column_drift"]) == {
        "income",
        "active",
        "category",
    }

    pd.testing.assert_frame_equal(
        reference,
        original_reference,
    )

    pd.testing.assert_frame_equal(
        current,
        original_current,
    )


def test_optional_engine_exception_uses_native_fallback():
    import pandas as pd
    from monitoring.drift_detector import detect_data_drift

    reference = pd.DataFrame({"income": list(range(500))})

    current = reference.copy()

    with (
        patch(
            "monitoring.drift_detector.load_dataframe",
            side_effect=[reference, current],
        ),
        patch(
            "monitoring.drift_detector.run_evidently_drift",
            side_effect=RuntimeError("Simulated optional engine failure"),
        ) as optional_engine,
    ):
        result = detect_data_drift()

        optional_engine.assert_called_once()

    assert result["available"] is True
    assert result["engine"] == "sydrel"
    assert result["drift_detected"] is False
    assert result["dataset_drift"] == 0.0
    assert result["fallback_reason"]
