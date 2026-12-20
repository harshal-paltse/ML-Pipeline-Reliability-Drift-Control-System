"""Composite reliability health scoring."""
from __future__ import annotations

from typing import Sequence

import pandas as pd

from sydrel.core.types import (
    DriftReport,
    HealthReport,
    HealthStatus,
    HealthWeights,
    PerformanceReport,
    QualityReport,
    ReferenceProfile,
    TaskType,
)
from sydrel.drift.detectors import DriftConfig, detect_drift
from sydrel.drift.profile import build_reference_profile
from sydrel.performance.evaluator import evaluate_performance
from sydrel.quality.validator import QualityConfig, validate_batch_quality


def compute_health_score(
    drift: DriftReport,
    quality: QualityReport,
    performance: PerformanceReport,
    *,
    weights: HealthWeights | None = None,
    degraded_threshold: float = 80.0,
    critical_threshold: float = 50.0,
) -> tuple[float, HealthStatus]:
    """Compute composite 0-100 health score and status bucket."""
    w = weights or HealthWeights()
    avg_conf = performance.confidence_metrics.get("avg_confidence", 1.0)
    imp_score = performance.importance_score

    penalty = (
        w.drift * drift.drift_score
        + w.quality * quality.failure_score
        + w.confidence * (1.0 - avg_conf)
        + w.importance * (1.0 - imp_score)
    )
    score = round(max(0.0, min(100.0, (1.0 - penalty) * 100.0)), 2)

    if score >= degraded_threshold:
        status = HealthStatus.HEALTHY
    elif score >= critical_threshold:
        status = HealthStatus.DEGRADED
    else:
        status = HealthStatus.CRITICAL

    return score, status


def evaluate_health(
    current: pd.DataFrame,
    reference: ReferenceProfile | pd.DataFrame,
    *,
    features: list[str] | None = None,
    y_pred: Sequence | None = None,
    y_true: Sequence | None = None,
    confidences: Sequence[float] | None = None,
    y_prob: Sequence[float] | None = None,
    current_importances: dict[str, float] | None = None,
    drift_config: DriftConfig | None = None,
    quality_config: QualityConfig | None = None,
    weights: HealthWeights | None = None,
    degraded_threshold: float = 80.0,
    critical_threshold: float = 50.0,
) -> HealthReport:
    """Run end-to-end quality, drift, performance, and composite health evaluation."""
    ref_profile = (
        reference
        if isinstance(reference, ReferenceProfile)
        else build_reference_profile(reference, features=features)
    )

    quality_report = validate_batch_quality(
        current, reference=ref_profile, features=features, config=quality_config
    )
    drift_report = detect_drift(
        current, ref_profile, features=features, config=drift_config
    )
    perf_report = evaluate_performance(
        y_pred=y_pred,
        y_true=y_true,
        confidences=confidences,
        y_prob=y_prob,
        task_type=ref_profile.task_type if ref_profile else TaskType.CLASSIFICATION,
        baseline_metrics=ref_profile.baseline_metrics,
        baseline_importances=ref_profile.baseline_importances,
        current_importances=current_importances,
    )

    score, status = compute_health_score(
        drift_report,
        quality_report,
        perf_report,
        weights=weights,
        degraded_threshold=degraded_threshold,
        critical_threshold=critical_threshold,
    )

    warnings = [*drift_report.warnings, *perf_report.warnings]
    return HealthReport(
        model_name=ref_profile.model_name,
        model_version=ref_profile.model_version,
        health_score=score,
        status=status,
        drift=drift_report,
        quality=quality_report,
        performance=perf_report,
        warnings=warnings,
    )
