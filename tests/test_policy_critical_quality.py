"""Regression tests for independent critical data-quality enforcement."""

from __future__ import annotations

import pandas as pd
import pytest

from sydrel import evaluate_health
from sydrel.core.types import (
    DriftReport,
    FeatureQualityIssue,
    GateStatus,
    HealthReport,
    HealthStatus,
    PerformanceReport,
    QualityReport,
    Severity,
)
from sydrel.policy.engine import PolicyEngine
from sydrel.policy.schema import (
    PolicyRule,
    QualityPolicyConfig,
    ReliabilityPolicy,
)


def _issue(
    severity: Severity = Severity.CRITICAL,
) -> FeatureQualityIssue:
    return FeatureQualityIssue(
        feature="income",
        issue_type="high_null_rate",
        severity=severity,
        message="Input feature has excessive missing values.",
    )


def _report(
    issues: list[FeatureQualityIssue] | None = None,
    failure_score: float = 0.0,
    schema_valid: bool = True,
) -> HealthReport:
    return HealthReport(
        health_score=92.5,
        status=HealthStatus.HEALTHY,
        drift=DriftReport(),
        quality=QualityReport(
            row_count=100,
            failure_score=failure_score,
            schema_valid=schema_valid,
            issues=issues or [],
        ),
        performance=PerformanceReport(),
    )


def _quality_rule(decision):
    return next(
        item for item in decision.evaluations if item.rule_id == "quality.no_critical_issues"
    )


def test_all_null_feature_blocks_default_gate():
    """Reproduce the real quality-score dilution regression."""
    reference = pd.DataFrame(
        {
            "age": range(100),
            "income": range(100),
            "credit_score": range(100),
            "loan_amount": range(100),
        },
        dtype=float,
    )

    current = reference.copy()
    current["income"] = float("nan")

    report = evaluate_health(current, reference)

    assert report.quality.schema_valid
    assert report.quality.failure_score == pytest.approx(0.25)
    assert any(
        issue.severity == Severity.CRITICAL and issue.feature == "income"
        for issue in report.quality.issues
    )

    decision = PolicyEngine().evaluate(report)

    assert decision.status == GateStatus.FAIL, "critical data quality must block deployment"
    assert not decision.passed
    assert decision.exit_code == 1
    assert not _quality_rule(decision).passed
    assert _quality_rule(decision).actual_value == 1.0


def test_healthy_report_passes_critical_quality_check():
    decision = PolicyEngine().evaluate(_report())

    assert decision.status == GateStatus.PASS
    assert decision.passed
    assert decision.exit_code == 0
    assert _quality_rule(decision).passed
    assert _quality_rule(decision).actual_value == 0.0


@pytest.mark.parametrize(
    "severity",
    [
        Severity.INFO,
        Severity.LOW,
        Severity.MEDIUM,
        Severity.HIGH,
    ],
)
def test_noncritical_severity_does_not_trigger_critical_rule(severity):
    score = 0.25 if severity == Severity.HIGH else 0.0
    report = _report([_issue(severity)], failure_score=score)
    decision = PolicyEngine().evaluate(report)

    expected = GateStatus.WARN if severity == Severity.HIGH else GateStatus.PASS

    assert decision.status == expected
    assert decision.exit_code == 0
    assert _quality_rule(decision).passed


def test_critical_enforcement_can_be_explicitly_disabled():
    policy = ReliabilityPolicy(quality=QualityPolicyConfig(fail_on_critical=False))
    report = _report([_issue()], failure_score=0.25)

    decision = PolicyEngine().evaluate(report, policy)

    assert decision.status == GateStatus.WARN
    assert decision.passed
    assert decision.exit_code == 0
    assert all(item.rule_id != "quality.no_critical_issues" for item in decision.evaluations)


def test_opt_out_preserves_required_schema_validation():
    policy = ReliabilityPolicy(quality=QualityPolicyConfig(fail_on_critical=False))
    report = _report(
        [_issue()],
        failure_score=0.25,
        schema_valid=False,
    )

    decision = PolicyEngine().evaluate(report, policy)

    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1
    assert any(
        item.rule_id == "quality.schema_valid" and not item.passed for item in decision.evaluations
    )


def test_opt_out_preserves_aggregate_failure_threshold():
    policy = ReliabilityPolicy(quality=QualityPolicyConfig(fail_on_critical=False))
    report = _report([_issue()], failure_score=0.50)

    decision = PolicyEngine().evaluate(report, policy)

    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1
    assert any(
        item.rule_id == "quality.max_failure_fail" and not item.passed
        for item in decision.evaluations
    )


def test_custom_rule_can_count_critical_quality_issues():
    policy = ReliabilityPolicy(
        quality=QualityPolicyConfig(fail_on_critical=False),
        custom_rules=[
            PolicyRule(
                id="custom.critical_count",
                metric="quality.critical_issue_count",
                operator="eq",
                threshold=0,
                action="fail",
            )
        ],
    )

    report = _report(
        [
            _issue(),
            _issue().model_copy(update={"feature": "credit_score"}),
            _issue(Severity.HIGH),
        ],
        failure_score=0.25,
    )

    decision = PolicyEngine().evaluate(report, policy)

    assert decision.status == GateStatus.FAIL

    rule = next(item for item in decision.evaluations if item.rule_id == "custom.critical_count")

    assert rule.actual_value == 2.0
    assert not rule.passed


def test_empty_batch_blocks_independently_of_schema_requirement():
    policy = ReliabilityPolicy(quality=QualityPolicyConfig(require_valid_schema=False))

    issue = FeatureQualityIssue(
        feature="__batch__",
        issue_type="empty_batch",
        severity=Severity.CRITICAL,
        message="Input batch contains zero rows.",
    )

    report = _report(
        [issue],
        failure_score=0.0,
        schema_valid=False,
    )

    report.quality.row_count = 0

    decision = PolicyEngine().evaluate(report, policy)

    assert decision.status == GateStatus.FAIL
    assert not _quality_rule(decision).passed


def test_legacy_yaml_defaults_to_critical_enforcement():
    policy = ReliabilityPolicy.from_yaml_text(
        "quality:\n  require_valid_schema: true\n  max_failure_score_fail: 0.30\n"
    )

    assert policy.quality.fail_on_critical is True


@pytest.mark.parametrize("enabled", [True, False])
def test_critical_policy_yaml_roundtrip(enabled):
    policy = ReliabilityPolicy(quality=QualityPolicyConfig(fail_on_critical=enabled))

    restored = ReliabilityPolicy.from_yaml_text(policy.to_yaml())

    assert restored.quality.fail_on_critical is enabled
