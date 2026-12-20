"""Evidence-based incident diagnosis engine correlating drift, quality, confidence, and performance."""

from __future__ import annotations

from sydrel.core.types import HealthReport, HealthStatus, ReferenceProfile, Severity
from sydrel.diagnosis.models import (
    DiagnosisHypothesis,
    EvidenceItem,
    IncidentDiagnosis,
    RootCauseCategory,
)


class DiagnosisEngine:
    """Correlates multi-signal reliability outputs into ranked root-cause hypotheses."""

    def diagnose(
        self,
        report: HealthReport,
        reference: ReferenceProfile | None = None,
    ) -> IncidentDiagnosis:
        hypotheses: list[DiagnosisHypothesis] = []
        importances = reference.baseline_importances if reference else {}

        # ── 1. Schema Drift (missing columns / dtype mismatches / empty batch) ────
        schema_issues = [
            i
            for i in report.quality.issues
            if i.issue_type in ("missing_column", "dtype_mismatch", "empty_batch")
        ]
        if schema_issues:
            affected = sorted({i.feature for i in schema_issues})
            ev = [
                EvidenceItem(
                    signal="schema",
                    metric=i.issue_type,
                    observed=str(i.value) if i.value is not None else "missing",
                    expected_or_threshold=str(i.threshold) if i.threshold is not None else "valid",
                    weight=0.95,
                    detail=i.message,
                )
                for i in schema_issues
            ]
            hypotheses.append(
                DiagnosisHypothesis(
                    category=RootCauseCategory.SCHEMA_DRIFT,
                    confidence=0.95,
                    severity=Severity.CRITICAL,
                    summary=f"Schema contract broken on {len(affected)} feature(s): {', '.join(affected)}.",
                    affected_features=affected,
                    evidence=ev,
                    recommended_actions=[
                        "Quarantine incoming batch and block automated retraining.",
                        "Inspect upstream feature producer / ETL schema changes.",
                        "Restore expected feature columns and dtypes before inference.",
                    ],
                )
            )

        # ── 2. Upstream Data Corruption (null spikes, constant columns, OOR) ──────
        corruption_issues = [
            i
            for i in report.quality.issues
            if i.issue_type
            in ("high_null_rate", "constant_feature", "out_of_range", "unseen_categories")
        ]
        if corruption_issues:
            affected = sorted({i.feature for i in corruption_issues})
            high_count = sum(
                1 for i in corruption_issues if i.severity in (Severity.HIGH, Severity.CRITICAL)
            )
            if high_count > 0:
                conf = min(0.96, 0.78 + 0.08 * len(corruption_issues) + 0.08 * high_count)
            else:
                conf = min(0.65, 0.45 + 0.08 * len(corruption_issues))
            ev = [
                EvidenceItem(
                    signal="data_quality",
                    metric=f"{i.feature}.{i.issue_type}",
                    observed=i.value if i.value is not None else "violated",
                    expected_or_threshold=i.threshold if i.threshold is not None else "nominal",
                    weight=0.85 if i.severity in (Severity.HIGH, Severity.CRITICAL) else 0.6,
                    detail=i.message,
                )
                for i in corruption_issues
            ]
            # Note if drift co-occurs on the same corrupted features
            corrupted_and_drifted = sorted(set(affected) & set(report.drift.drifted_features))
            if corrupted_and_drifted:
                ev.append(
                    EvidenceItem(
                        signal="correlation",
                        metric="corrupted_drifted_overlap",
                        observed=len(corrupted_and_drifted),
                        expected_or_threshold=0,
                        weight=0.80,
                        detail=(
                            f"Features {', '.join(corrupted_and_drifted)} show both quality failure and "
                            "statistical drift — drift is likely an artifact of upstream data corruption."
                        ),
                    )
                )
            hypotheses.append(
                DiagnosisHypothesis(
                    category=RootCauseCategory.UPSTREAM_DATA_CORRUPTION,
                    confidence=round(conf, 3),
                    severity=Severity.CRITICAL if high_count > 0 else Severity.HIGH,
                    summary=f"Upstream data integrity issues on {len(affected)} feature(s): {', '.join(affected)}.",
                    affected_features=affected,
                    evidence=ev,
                    recommended_actions=[
                        "Quarantine affected records or fall back to safe default/baseline model.",
                        "Audit upstream sensor/ETL pipelines for null or constant value regressions.",
                        "Do not retrain on corrupted batches.",
                    ],
                )
            )

        # ── 3. Covariate Shift (clean schema/quality, statistical input shift) ────
        quality_failed_feats = {
            f for f, failed in report.quality.feature_failures.items() if failed
        }
        clean_drifted = [
            r
            for r in report.drift.features
            if r.is_drifted and r.feature not in quality_failed_feats
        ]
        if clean_drifted:
            affected = [r.feature for r in clean_drifted]
            max_psi = max(r.psi for r in clean_drifted)
            imp_weight_sum = sum(float(importances.get(r.feature, 0.0)) for r in clean_drifted)
            cap = 0.78 if quality_failed_feats else 0.88
            conf = min(
                cap,
                0.50
                + 0.15 * len(clean_drifted)
                + min(0.25, max_psi * 0.5)
                + min(0.15, imp_weight_sum * 0.3),
            )
            ev = [
                EvidenceItem(
                    signal="drift",
                    metric=f"{r.feature}.{r.method}",
                    observed=round(max(r.psi, r.statistic), 4),
                    expected_or_threshold=0.10,
                    weight=0.80 if importances.get(r.feature, 0.0) > 0.1 else 0.65,
                    detail=(
                        f"Feature '{r.feature}' drifted (stat={r.statistic:.3f}, p={r.p_value:.4f}, "
                        f"PSI={r.psi:.3f}, mean_diff={r.mean_diff:.3f})."
                    ),
                )
                for r in clean_drifted
            ]
            if imp_weight_sum > 0:
                ev.append(
                    EvidenceItem(
                        signal="importance_correlation",
                        metric="drifted_importance_mass",
                        observed=round(imp_weight_sum, 4),
                        expected_or_threshold=0.0,
                        weight=0.75,
                        detail=f"Drifted features carry {imp_weight_sum:.1%} of baseline model importance.",
                    )
                )
            sev = (
                Severity.CRITICAL
                if (
                    max_psi >= 0.25
                    or len(clean_drifted) >= max(2, report.drift.total_features // 2)
                )
                else Severity.HIGH
            )
            hypotheses.append(
                DiagnosisHypothesis(
                    category=RootCauseCategory.COVARIATE_SHIFT,
                    confidence=round(conf, 3),
                    severity=sev,
                    summary=f"Input distribution shifted on {len(affected)} feature(s): {', '.join(affected)}.",
                    affected_features=affected,
                    evidence=ev,
                    recommended_actions=[
                        "Verify whether population shift reflects real-world seasonality or segment expansion.",
                        "Collect labeled ground-truth samples from the shifted segment before retraining.",
                        "Run shadow evaluation of candidate retrained model prior to promotion.",
                    ],
                )
            )

        # ── 4. Concept Drift (labeled performance drop not explained by covariate shift) ──
        acc_delta = report.performance.baseline_deltas.get("accuracy")
        f1_delta = report.performance.baseline_deltas.get("f1_score")
        r2_delta = report.performance.baseline_deltas.get("r2")
        perf_drops = [
            (k, d)
            for k, d in [("accuracy", acc_delta), ("f1_score", f1_delta), ("r2", r2_delta)]
            if d is not None and d < -0.03
        ]
        if perf_drops:
            ev = [
                EvidenceItem(
                    signal="performance",
                    metric=f"delta.{k}",
                    observed=round(d, 4),
                    expected_or_threshold=-0.03,
                    weight=0.90,
                    detail=f"Supervised metric '{k}' degraded by {abs(d):.2%} vs baseline.",
                )
                for k, d in perf_drops
            ]
            avg_conf = report.performance.confidence_metrics.get("avg_confidence")
            if avg_conf is not None and avg_conf >= 0.75:
                ev.append(
                    EvidenceItem(
                        signal="overconfidence",
                        metric="avg_confidence",
                        observed=avg_conf,
                        expected_or_threshold=0.75,
                        weight=0.75,
                        detail="Model remains highly confident despite falling accuracy (classic concept drift signal).",
                    )
                )
            max_drop = max(abs(d) for _, d in perf_drops)
            hypotheses.append(
                DiagnosisHypothesis(
                    category=RootCauseCategory.CONCEPT_DRIFT,
                    confidence=round(min(0.97, 0.78 + max_drop * 1.5), 3),
                    severity=Severity.CRITICAL if max_drop >= 0.08 else Severity.HIGH,
                    summary="Target relationship shifted: supervised accuracy/F1 degraded against baseline.",
                    affected_features=[],
                    evidence=ev,
                    recommended_actions=[
                        "Trigger controlled retraining on recent verified labeled data.",
                        "If recent labels are scarce, roll back to last known stable model version.",
                    ],
                )
            )

        # ── 5. Calibration Decay ──────────────────────────────────────────────────
        avg_conf = report.performance.confidence_metrics.get("avg_confidence")
        low_ratio = report.performance.confidence_metrics.get("low_confidence_ratio")
        ece = report.performance.calibration_metrics.get("ece")
        if (avg_conf is not None and avg_conf < 0.65) or (ece is not None and ece > 0.10):
            ev = []
            if avg_conf is not None and avg_conf < 0.65:
                ev.append(
                    EvidenceItem(
                        signal="confidence",
                        metric="avg_confidence",
                        observed=avg_conf,
                        expected_or_threshold=0.65,
                        weight=0.75,
                        detail=f"Average prediction confidence dropped to {avg_conf:.1%}.",
                    )
                )
            if low_ratio is not None and low_ratio > 0.20:
                ev.append(
                    EvidenceItem(
                        signal="confidence",
                        metric="low_confidence_ratio",
                        observed=low_ratio,
                        expected_or_threshold=0.20,
                        weight=0.70,
                        detail=f"{low_ratio:.1%} of predictions fell below confidence threshold.",
                    )
                )
            if ece is not None and ece > 0.10:
                ev.append(
                    EvidenceItem(
                        signal="calibration",
                        metric="ece",
                        observed=ece,
                        expected_or_threshold=0.10,
                        weight=0.85,
                        detail=f"Expected Calibration Error (ECE={ece:.3f}) exceeds 0.10.",
                    )
                )
            hypotheses.append(
                DiagnosisHypothesis(
                    category=RootCauseCategory.CALIBRATION_DECAY,
                    confidence=0.72,
                    severity=Severity.MEDIUM if report.health_score >= 50 else Severity.HIGH,
                    summary="Prediction probabilities are under-confident or poorly calibrated.",
                    affected_features=[],
                    evidence=ev,
                    recommended_actions=[
                        "Apply post-hoc probability calibration (Platt scaling / isotonic regression) on recent validation set.",
                        "Route low-confidence predictions to human review or conservative fallback.",
                    ],
                )
            )

        # ── 6. Feature Importance Shift ───────────────────────────────────────────
        if report.performance.importance_score < 0.75:
            hypotheses.append(
                DiagnosisHypothesis(
                    category=RootCauseCategory.FEATURE_IMPORTANCE_SHIFT,
                    confidence=0.68,
                    severity=Severity.MEDIUM,
                    summary=f"Feature importance cosine similarity dropped to {report.performance.importance_score:.2f}.",
                    affected_features=[],
                    evidence=[
                        EvidenceItem(
                            signal="importance",
                            metric="importance_score",
                            observed=report.performance.importance_score,
                            expected_or_threshold=0.75,
                            weight=0.70,
                            detail="Model reliance across features diverged significantly from reference baseline.",
                        )
                    ],
                    recommended_actions=[
                        "Audit top-shifted features for leakage, encoding changes, or upstream scaling bugs.",
                    ],
                )
            )

        # Rank hypotheses by confidence descending
        hypotheses.sort(key=lambda h: h.confidence, reverse=True)
        is_incident = bool(hypotheses) or report.status != HealthStatus.HEALTHY

        if not hypotheses:
            nominal = DiagnosisHypothesis(
                category=RootCauseCategory.NOMINAL,
                confidence=0.95,
                severity=Severity.INFO,
                summary="All monitored reliability signals are within healthy bounds.",
                recommended_actions=["Continue standard monitoring."],
            )
            return IncidentDiagnosis(
                model_name=report.model_name,
                model_version=report.model_version,
                health_score=report.health_score,
                health_status=report.status,
                is_incident=is_incident,
                primary_cause=nominal,
                hypotheses=[nominal],
                narrative=f"Model '{report.model_name}' ({report.model_version}) is healthy (score={report.health_score:.1f}/100).",
            )

        primary = hypotheses[0]
        narrative = (
            f"Incident detected for '{report.model_name}' ({report.model_version}) "
            f"[health={report.health_score:.1f}/100, status={report.status.value}]. "
            f"Primary suspected cause: {primary.category.value} (confidence={primary.confidence:.0%}) — {primary.summary}"
        )
        return IncidentDiagnosis(
            model_name=report.model_name,
            model_version=report.model_version,
            health_score=report.health_score,
            health_status=report.status,
            is_incident=True,
            primary_cause=primary,
            hypotheses=hypotheses,
            narrative=narrative,
        )
