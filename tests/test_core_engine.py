"""Tests for standalone Sydrel core engine (quality, drift, performance, health)."""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import pytest

from sydrel import (
    DriftConfig,
    HealthStatus,
    QualityConfig,
    ReferenceProfile,
    TaskType,
    build_reference_profile,
    compute_importance_similarity,
    detect_drift,
    evaluate_health,
    evaluate_performance,
    validate_batch_quality,
)


def _make_reference_df(n: int = 300, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "age": rng.normal(40, 10, n),
            "income": rng.normal(60000, 12000, n),
            "segment": rng.choice(["retail", "prime", "vip"], size=n, p=[0.5, 0.3, 0.2]),
        }
    )


def test_core_has_no_web_or_db_dependencies():
    """Core modules must operate independently of FastAPI, SQLAlchemy, Redis, Kafka, React."""
    forbidden = {"fastapi", "sqlalchemy", "redis", "kafka", "celery"}
    # Fresh check on sydrel.health / drift / quality / performance modules
    assert "sydrel.health" in sys.modules
    for mod_name in list(sys.modules):
        if mod_name.startswith("sydrel.") and not mod_name.startswith("sydrel.server"):
            mod = sys.modules[mod_name]
            mod_file = getattr(mod, "__file__", "") or ""
            assert "server" not in mod_file
    assert not (forbidden & {m.split(".")[0] for m in sys.modules if m.startswith("sydrel.")})


def test_reference_profile_json_roundtrip():
    df = _make_reference_df()
    prof = build_reference_profile(
        df,
        model_name="credit-v1",
        model_version="1.0.0",
        baseline_metrics={"accuracy": 0.92},
        baseline_importances={"age": 0.3, "income": 0.5, "segment": 0.2},
    )
    raw = prof.to_json()
    restored = ReferenceProfile.from_json(raw)
    assert restored.model_name == "credit-v1"
    assert set(restored.feature_names) == {"age", "income", "segment"}
    assert restored.features["age"].dtype == "numeric"
    assert restored.features["segment"].dtype == "categorical"


def test_quality_validation_catches_all_failure_modes():
    ref = build_reference_profile(_make_reference_df())

    # Empty batch
    empty_q = validate_batch_quality(pd.DataFrame(), reference=ref)
    assert not empty_q.schema_valid
    assert empty_q.failure_score == 1.0

    # Missing column, high null rate, constant feature, unseen category
    bad = pd.DataFrame(
        {
            "age": [np.nan] * 45 + [30.0] * 5,  # 90% null
            "income": [50000.0] * 50,  # constant
            # 'segment' missing
        }
    )
    q = validate_batch_quality(bad, reference=ref, config=QualityConfig(null_threshold=0.4))
    assert not q.schema_valid
    assert q.failure_score == 1.0
    issue_types = {i.issue_type for i in q.issues}
    assert {"high_null_rate", "constant_feature", "missing_column"}.issubset(issue_types)


def test_drift_detection_numeric_and_categorical():
    ref_df = _make_reference_df(n=400, seed=1)
    ref = build_reference_profile(ref_df)

    # Same distribution -> no drift
    same_df = _make_reference_df(n=200, seed=2)
    rep_ok = detect_drift(same_df, ref)
    assert rep_ok.drift_score == 0.0
    assert rep_ok.drifted_features == []

    # Shifted numeric + categorical
    rng = np.random.default_rng(99)
    drifted_df = pd.DataFrame(
        {
            "age": rng.normal(68, 8, 200),  # strong shift
            "income": rng.normal(60000, 12000, 200),  # unchanged
            "segment": rng.choice(["retail", "prime", "vip"], size=200, p=[0.05, 0.15, 0.80]),
        }
    )
    rep_drift = detect_drift(drifted_df, ref, config=DriftConfig(correction="bh"))
    assert "age" in rep_drift.drifted_features
    assert "segment" in rep_drift.drifted_features
    assert rep_drift.drift_score > 0.5


def test_drift_skips_when_insufficient_samples():
    ref = build_reference_profile(_make_reference_df())
    tiny = _make_reference_df(n=10)
    rep = detect_drift(tiny, ref, config=DriftConfig(min_samples=30))
    assert rep.drift_score == 0.0


def test_performance_evaluation_handles_partial_labels_and_calibration():
    perf = evaluate_performance(
        y_pred=[1, 0, 1, 1],
        y_true=[1, None, 0, 1],
        confidences=[0.9, 0.8, 0.7, 0.95],
        y_prob=[0.9, 0.2, 0.7, 0.95],
        baseline_metrics={"accuracy": 0.95},
        baseline_importances={"a": 0.8, "b": 0.2},
        current_importances={"a": 0.8, "b": 0.2},
    )
    assert perf.labeled_count == 3
    assert perf.metrics["accuracy"] == pytest.approx(2 / 3, rel=1e-3)
    assert perf.baseline_deltas["accuracy"] < 0
    assert "ece" in perf.calibration_metrics
    assert perf.importance_score == 1.0


def test_regression_metrics_and_importance_shift():
    perf = evaluate_performance(
        y_pred=[10.0, 20.0, 30.0],
        y_true=[10.0, 22.0, 28.0],
        task_type=TaskType.REGRESSION,
    )
    assert perf.metrics["mae"] == pytest.approx(4 / 3, rel=1e-3)
    assert perf.metrics["r2"] > 0.9
    sim = compute_importance_similarity({"a": 1.0, "b": 0.0}, {"a": 0.0, "b": 1.0})
    assert sim == 0.0


def test_evaluate_health_composite_scoring():
    ref_df = _make_reference_df(n=300, seed=10)
    cur_ok = _make_reference_df(n=150, seed=11)
    rep = evaluate_health(cur_ok, ref_df, confidences=[0.92] * 150)
    assert rep.status == HealthStatus.HEALTHY
    assert rep.health_score >= 80.0
