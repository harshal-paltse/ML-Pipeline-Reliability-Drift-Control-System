"""Policy evaluation engine for runtime SLOs and CI/CD reliability gates."""

from __future__ import annotations

import math
import operator as _op
from typing import Callable

from pydantic import BaseModel, Field

from sydrel.core.types import GateStatus, HealthReport, Severity
from sydrel.policy.schema import ReliabilityPolicy

_OPERATORS: dict[str, Callable[[float, float], bool]] = {
    "lt": _op.lt,
    "lte": _op.le,
    "gt": _op.gt,
    "gte": _op.ge,
    "eq": _op.eq,
}


class RuleEvaluation(BaseModel):
    rule_id: str
    metric: str
    actual_value: float | bool | None = None
    operator: str
    threshold: float | bool
    passed: bool
    action: str
    message: str


class GateDecision(BaseModel):
    """Structured outcome of evaluating a HealthReport against a ReliabilityPolicy."""

    status: GateStatus
    passed: bool
    exit_code: int
    policy_name: str
    health_score: float
    evaluations: list[RuleEvaluation] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: str = ""

    def to_markdown(self) -> str:
        badge = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[self.status.value]
        lines = [
            f"## Sydrel Reliability Gate: **{badge}**",
            f"- **Policy:** `{self.policy_name}`",
            f"- **Health Score:** `{self.health_score:.2f} / 100`",
            f"- **Checks Run:** `{len(self.evaluations)}` | **Failures:** `{len(self.failures)}` | **Warnings:** `{len(self.warnings)}`",
        ]
        if self.failures:
            lines.append("\n### Blocking Failures")
            lines.extend(f"- {msg}" for msg in self.failures)
        if self.warnings:
            lines.append("\n### Warnings")
            lines.extend(f"- {msg}" for msg in self.warnings)
        return "\n".join(lines)


def _extract_metric_map(report: HealthReport) -> dict[str, float]:
    """Flatten report metrics into dotted keys for declarative custom rules."""
    m: dict[str, float] = {
        "health.score": report.health_score,
        "drift.score": report.drift.drift_score,
        "drift.max_psi": max((f.psi for f in report.drift.features), default=0.0),
        "quality.failure_score": report.quality.failure_score,
        "quality.critical_issue_count": float(
            sum(issue.severity == Severity.CRITICAL for issue in report.quality.issues)
        ),
        "quality.schema_valid": 1.0 if report.quality.schema_valid else 0.0,
        "performance.importance_score": report.performance.importance_score,
        "performance.labeled_count": float(report.performance.labeled_count),
    }
    for k, v in report.performance.metrics.items():
        m[f"performance.{k}"] = float(v)
    for k, v in report.performance.confidence_metrics.items():
        m[f"confidence.{k}"] = float(v)
    for k, v in report.performance.calibration_metrics.items():
        m[f"calibration.{k}"] = float(v)
    for k, v in report.performance.baseline_deltas.items():
        m[f"delta.{k}"] = float(v)
    for f in report.drift.features:
        m[f"feature.{f.feature}.psi"] = f.psi
        m[f"feature.{f.feature}.p_value"] = f.p_value
        m[f"feature.{f.feature}.statistic"] = f.statistic
    return m


def _validate_runtime_metrics(
    report: HealthReport, policy: ReliabilityPolicy
) -> tuple[list[RuleEvaluation], dict[str, float]]:
    """Reject invalid evidence before reliability policy comparisons."""
    invalid: list[RuleEvaluation] = []

    def check(
        metric: str,
        value: float | None,
        *,
        minimum: float | None = None,
        maximum: float | None = None,
    ) -> None:
        if value is None:
            return

        if (
            math.isfinite(value)
            and (minimum is None or value >= minimum)
            and (maximum is None or value <= maximum)
        ):
            return

        expected = "a finite number"

        if minimum is not None and maximum is not None:
            expected += f" between {minimum:g} and {maximum:g}"
        elif minimum is not None:
            expected += f" greater than or equal to {minimum:g}"

        invalid.append(
            RuleEvaluation(
                rule_id=f"input.valid.{metric}",
                metric=metric,
                actual_value=False,
                operator="eq",
                threshold=True,
                passed=False,
                action="fail",
                message=f"Invalid runtime metric '{metric}': {value!r}; expected {expected}.",
            )
        )

    active_custom = {rule.metric for rule in policy.custom_rules if rule.enabled}

    for feature in report.drift.features:
        check(
            f"feature.{feature.feature}.psi",
            feature.psi,
            minimum=0.0,
        )

    check(
        "confidence.avg_confidence",
        report.performance.confidence_metrics.get("avg_confidence"),
        minimum=0.0,
        maximum=1.0,
    )

    if policy.performance.min_accuracy_fail is not None or "performance.accuracy" in active_custom:
        check(
            "performance.accuracy",
            report.performance.metrics.get("accuracy"),
            minimum=0.0,
            maximum=1.0,
        )

    if policy.performance.max_accuracy_drop_fail is not None or "delta.accuracy" in active_custom:
        check(
            "delta.accuracy",
            report.performance.baseline_deltas.get("accuracy"),
            minimum=-1.0,
            maximum=1.0,
        )

    if policy.performance.max_ece_warn is not None or "calibration.ece" in active_custom:
        check(
            "calibration.ece",
            report.performance.calibration_metrics.get("ece"),
            minimum=0.0,
            maximum=1.0,
        )

    if invalid:
        return invalid, {}

    flat_metrics = _extract_metric_map(report)

    for metric in sorted(active_custom):
        if metric in flat_metrics:
            check(metric, flat_metrics[metric])

    return invalid, flat_metrics


class PolicyEngine:
    """Evaluates HealthReport instances against ReliabilityPolicy SLOs."""

    def evaluate(
        self,
        report: HealthReport,
        policy: ReliabilityPolicy | None = None,
        *,
        strict_warnings: bool = False,
    ) -> GateDecision:
        pol = policy or ReliabilityPolicy()
        invalid, flat_metrics = _validate_runtime_metrics(report, pol)

        if invalid:
            failures = [evaluation.message for evaluation in invalid]

            return GateDecision(
                status=GateStatus.FAIL,
                passed=False,
                exit_code=1,
                policy_name=pol.name,
                health_score=report.health_score,
                evaluations=invalid,
                failures=failures,
                summary=(
                    f"Gate FAIL: {len(failures)} failure(s), 0 warning(s) "
                    f"(health={report.health_score:.1f})."
                ),
            )

        evals: list[RuleEvaluation] = []

        def record(
            rule_id: str,
            metric: str,
            actual: float | bool | None,
            op_name: str,
            threshold: float | bool,
            passed: bool,
            action: str,
            msg: str,
            *,
            success_msg: str | None = None,
        ) -> None:
            evals.append(
                RuleEvaluation(
                    rule_id=rule_id,
                    metric=metric,
                    actual_value=actual,
                    operator=op_name,
                    threshold=threshold,
                    passed=passed,
                    action=action,
                    message=(success_msg if passed and success_msg is not None else msg),
                )
            )

        # 1. Health score SLOs
        record(
            "health.min_fail",
            "health.score",
            report.health_score,
            "gte",
            pol.health.min_score_fail,
            report.health_score >= pol.health.min_score_fail,
            "fail",
            f"Health score {report.health_score:.1f} below critical floor {pol.health.min_score_fail:.1f}.",
            success_msg="Health score meets the critical minimum.",
        )
        record(
            "health.min_warn",
            "health.score",
            report.health_score,
            "gte",
            pol.health.min_score_warn,
            report.health_score >= pol.health.min_score_warn,
            "warn",
            f"Health score {report.health_score:.1f} below warning threshold {pol.health.min_score_warn:.1f}.",
            success_msg="Health score meets the warning minimum.",
        )

        # 2. Schema & Data Quality SLOs
        if pol.quality.fail_on_critical:
            critical_count = flat_metrics["quality.critical_issue_count"]
            record(
                "quality.no_critical_issues",
                "quality.critical_issue_count",
                critical_count,
                "eq",
                0.0,
                critical_count == 0.0,
                "fail",
                f"Detected {critical_count:g} critical data quality issue(s).",
                success_msg="No critical data quality issues detected.",
            )
        if pol.quality.require_valid_schema:
            record(
                "quality.schema_valid",
                "quality.schema_valid",
                report.quality.schema_valid,
                "eq",
                True,
                report.quality.schema_valid,
                "fail",
                "Input batch failed required schema validation.",
                success_msg="Input batch passed required schema validation.",
            )
        record(
            "quality.max_failure_fail",
            "quality.failure_score",
            report.quality.failure_score,
            "lte",
            pol.quality.max_failure_score_fail,
            report.quality.failure_score <= pol.quality.max_failure_score_fail,
            "fail",
            f"Feature failure score {report.quality.failure_score:.2f} exceeds {pol.quality.max_failure_score_fail:.2f}.",
            success_msg="Feature failure score is within the critical limit.",
        )
        record(
            "quality.max_failure_warn",
            "quality.failure_score",
            report.quality.failure_score,
            "lte",
            pol.quality.max_failure_score_warn,
            report.quality.failure_score <= pol.quality.max_failure_score_warn,
            "warn",
            f"Feature failure score {report.quality.failure_score:.2f} exceeds warning {pol.quality.max_failure_score_warn:.2f}.",
            success_msg="Feature failure score is within the warning limit.",
        )

        # 3. Drift SLOs
        record(
            "drift.max_score_fail",
            "drift.score",
            report.drift.drift_score,
            "lte",
            pol.drift.max_drift_score_fail,
            report.drift.drift_score <= pol.drift.max_drift_score_fail,
            "fail",
            f"Aggregate drift score {report.drift.drift_score:.2f} exceeds {pol.drift.max_drift_score_fail:.2f}.",
            success_msg="Aggregate drift score is within the critical limit.",
        )
        record(
            "drift.max_score_warn",
            "drift.score",
            report.drift.drift_score,
            "lte",
            pol.drift.max_drift_score_warn,
            report.drift.drift_score <= pol.drift.max_drift_score_warn,
            "warn",
            f"Aggregate drift score {report.drift.drift_score:.2f} exceeds warning {pol.drift.max_drift_score_warn:.2f}.",
            success_msg="Aggregate drift score is within the warning limit.",
        )
        max_psi = max((f.psi for f in report.drift.features), default=0.0)
        record(
            "drift.max_psi_fail",
            "drift.max_psi",
            max_psi,
            "lte",
            pol.drift.max_feature_psi_fail,
            max_psi <= pol.drift.max_feature_psi_fail,
            "fail",
            f"Max feature PSI {max_psi:.3f} exceeds {pol.drift.max_feature_psi_fail:.3f}.",
            success_msg="Maximum feature PSI is within the critical limit.",
        )
        record(
            "drift.max_psi_warn",
            "drift.max_psi",
            max_psi,
            "lte",
            pol.drift.max_feature_psi_warn,
            max_psi <= pol.drift.max_feature_psi_warn,
            "warn",
            f"Max feature PSI {max_psi:.3f} exceeds warning {pol.drift.max_feature_psi_warn:.3f}.",
            success_msg="Maximum feature PSI is within the warning limit.",
        )

        # 4. Confidence & Supervised Performance SLOs (evaluated when metric is present)
        avg_conf = report.performance.confidence_metrics.get("avg_confidence")
        if avg_conf is not None:
            record(
                "confidence.min_fail",
                "confidence.avg_confidence",
                avg_conf,
                "gte",
                pol.performance.min_avg_confidence_fail,
                avg_conf >= pol.performance.min_avg_confidence_fail,
                "fail",
                f"Average confidence {avg_conf:.3f} below {pol.performance.min_avg_confidence_fail:.3f}.",
                success_msg="Average confidence meets the critical minimum.",
            )
            record(
                "confidence.min_warn",
                "confidence.avg_confidence",
                avg_conf,
                "gte",
                pol.performance.min_avg_confidence_warn,
                avg_conf >= pol.performance.min_avg_confidence_warn,
                "warn",
                f"Average confidence {avg_conf:.3f} below warning {pol.performance.min_avg_confidence_warn:.3f}.",
                success_msg="Average confidence meets the warning minimum.",
            )

        accuracy = report.performance.metrics.get("accuracy")
        if accuracy is not None and pol.performance.min_accuracy_fail is not None:
            record(
                "performance.min_accuracy",
                "performance.accuracy",
                accuracy,
                "gte",
                pol.performance.min_accuracy_fail,
                accuracy >= pol.performance.min_accuracy_fail,
                "fail",
                f"Accuracy {accuracy:.3f} below minimum {pol.performance.min_accuracy_fail:.3f}.",
                success_msg="Accuracy meets the required minimum.",
            )

        acc_delta = report.performance.baseline_deltas.get("accuracy")
        if acc_delta is not None and pol.performance.max_accuracy_drop_fail is not None:
            drop = -acc_delta
            record(
                "performance.max_accuracy_drop",
                "performance.accuracy_drop",
                drop,
                "lte",
                pol.performance.max_accuracy_drop_fail,
                drop <= pol.performance.max_accuracy_drop_fail,
                "fail",
                f"Accuracy dropped by {drop:.3f} (limit {pol.performance.max_accuracy_drop_fail:.3f}).",
                success_msg="Accuracy drop is within the permitted limit.",
            )

        ece = report.performance.calibration_metrics.get("ece")
        if ece is not None and pol.performance.max_ece_warn is not None:
            record(
                "calibration.max_ece",
                "calibration.ece",
                ece,
                "lte",
                pol.performance.max_ece_warn,
                ece <= pol.performance.max_ece_warn,
                "warn",
                f"Calibration ECE {ece:.3f} exceeds {pol.performance.max_ece_warn:.3f}.",
                success_msg="Calibration ECE is within the permitted limit.",
            )

        # 5. Custom rules
        for rule in pol.custom_rules:
            if not rule.enabled:
                continue

            if rule.metric not in flat_metrics:
                record(
                    rule.id,
                    rule.metric,
                    None,
                    rule.operator,
                    rule.threshold,
                    False,
                    rule.action,
                    f"Custom rule '{rule.id}': metric '{rule.metric}' is unavailable.",
                )
                continue
            val = flat_metrics[rule.metric]
            passed = _OPERATORS[rule.operator](val, rule.threshold)
            desc = rule.description or f"{rule.metric} ({val:.4g}) {rule.operator} {rule.threshold}"
            record(
                rule.id, rule.metric, val, rule.operator, rule.threshold, passed, rule.action, desc
            )

        failures = [e.message for e in evals if not e.passed and e.action == "fail"]
        warnings = [e.message for e in evals if not e.passed and e.action == "warn"]

        if failures or (strict_warnings and warnings):
            status = GateStatus.FAIL
            exit_code = 1
            passed_gate = False
        elif warnings:
            status = GateStatus.WARN
            exit_code = 0
            passed_gate = True
        else:
            status = GateStatus.PASS
            exit_code = 0
            passed_gate = True

        summary = (
            f"Gate {status.value.upper()}: {len(failures)} failure(s), {len(warnings)} warning(s) "
            f"(health={report.health_score:.1f})."
        )
        return GateDecision(
            status=status,
            passed=passed_gate,
            exit_code=exit_code,
            policy_name=pol.name,
            health_score=report.health_score,
            evaluations=evals,
            failures=failures,
            warnings=warnings,
            summary=summary,
        )
