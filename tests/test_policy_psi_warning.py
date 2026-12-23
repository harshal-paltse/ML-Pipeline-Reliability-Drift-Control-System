"""Regression tests for built-in PSI warning policy enforcement."""

import numpy as np
import pandas as pd
import pytest

from sydrel import (
    GateStatus,
    PolicyEngine,
    PolicyRule,
    ReliabilityPolicy,
    build_reference_profile,
    evaluate_health,
)
from sydrel.policy import DriftPolicyConfig


@pytest.fixture
def healthy_report():
    """Build a deterministic report with unrelated policy rules passing."""
    rng = np.random.default_rng(42)

    data = pd.DataFrame(
        {
            "income": rng.normal(50000, 10000, 300),
            "credit_score": rng.normal(700, 50, 300),
        }
    )

    reference = build_reference_profile(
        data,
        model_name="psi-warning-test",
        model_version="v1",
    )

    report = evaluate_health(
        data.copy(),
        reference,
        confidences=[0.95] * len(data),
    )

    report.health_score = 95.0
    report.quality.schema_valid = True
    report.quality.failure_score = 0.0
    report.drift.drift_score = 0.0
    report.performance.confidence_metrics["avg_confidence"] = 0.95

    assert len(report.drift.features) == 2

    for feature in report.drift.features:
        feature.psi = 0.0

    return report


def get_rule(decision, rule_id):
    """Retrieve exactly one evaluation for the requested rule."""
    matches = [evaluation for evaluation in decision.evaluations if evaluation.rule_id == rule_id]

    assert len(matches) == 1, f"Expected exactly one rule: {rule_id}"

    return matches[0]


@pytest.mark.parametrize(
    ("psi", "normal_status", "strict_status"),
    [
        (0.0, GateStatus.PASS, GateStatus.PASS),
        (0.10, GateStatus.PASS, GateStatus.PASS),
        (0.1499, GateStatus.PASS, GateStatus.PASS),
        (0.15, GateStatus.PASS, GateStatus.PASS),
        (0.1501, GateStatus.WARN, GateStatus.FAIL),
        (0.20, GateStatus.WARN, GateStatus.FAIL),
        (0.25, GateStatus.WARN, GateStatus.FAIL),
        (0.2999, GateStatus.WARN, GateStatus.FAIL),
        (0.30, GateStatus.WARN, GateStatus.FAIL),
        (0.3001, GateStatus.FAIL, GateStatus.FAIL),
        (0.40, GateStatus.FAIL, GateStatus.FAIL),
    ],
)
@pytest.mark.parametrize("strict", [False, True])
def test_default_psi_gate_boundaries(
    healthy_report,
    psi,
    normal_status,
    strict_status,
    strict,
):
    healthy_report.drift.features[0].psi = psi

    decision = PolicyEngine().evaluate(
        healthy_report,
        strict_warnings=strict,
    )

    expected = strict_status if strict else normal_status
    expected_exit = 1 if expected == GateStatus.FAIL else 0

    assert decision.status == expected
    assert decision.exit_code == expected_exit
    assert decision.passed is (expected_exit == 0)


@pytest.mark.parametrize(
    ("psi", "expected_passed"),
    [
        (0.0, True),
        (0.15, True),
        (0.1501, False),
        (0.25, False),
        (0.40, False),
    ],
)
def test_warning_rule_metadata(
    healthy_report,
    psi,
    expected_passed,
):
    healthy_report.drift.features[0].psi = psi

    decision = PolicyEngine().evaluate(healthy_report)

    result = get_rule(decision, "drift.max_psi_warn")

    assert result.metric == "drift.max_psi"
    assert result.actual_value == pytest.approx(psi)
    assert result.operator == "lte"
    assert result.threshold == pytest.approx(0.15)
    assert result.action == "warn"
    assert result.passed is expected_passed


@pytest.mark.parametrize(
    ("psi", "strict", "expected_status"),
    [
        (0.10, False, GateStatus.PASS),
        (0.1001, False, GateStatus.WARN),
        (0.20, False, GateStatus.WARN),
        (0.20, True, GateStatus.FAIL),
        (0.40, False, GateStatus.WARN),
        (0.4001, False, GateStatus.FAIL),
    ],
)
def test_custom_psi_thresholds(
    healthy_report,
    psi,
    strict,
    expected_status,
):
    policy = ReliabilityPolicy(
        drift=DriftPolicyConfig(
            max_feature_psi_warn=0.10,
            max_feature_psi_fail=0.40,
        )
    )

    healthy_report.drift.features[0].psi = psi

    decision = PolicyEngine().evaluate(
        healthy_report,
        policy,
        strict_warnings=strict,
    )

    assert decision.status == expected_status

    warning = get_rule(decision, "drift.max_psi_warn")
    failure = get_rule(decision, "drift.max_psi_fail")

    assert warning.threshold == pytest.approx(0.10)
    assert failure.threshold == pytest.approx(0.40)
    assert warning.passed is (psi <= 0.10)
    assert failure.passed is (psi <= 0.40)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (0.05, 0.25),
        (0.25, 0.05),
    ],
)
def test_maximum_psi_across_features(
    healthy_report,
    first,
    second,
):
    healthy_report.drift.features[0].psi = first
    healthy_report.drift.features[1].psi = second

    decision = PolicyEngine().evaluate(healthy_report)

    warning = get_rule(decision, "drift.max_psi_warn")
    failure = get_rule(decision, "drift.max_psi_fail")

    assert warning.actual_value == pytest.approx(0.25)
    assert failure.actual_value == pytest.approx(0.25)
    assert warning.passed is False
    assert failure.passed is True
    assert decision.status == GateStatus.WARN


def test_passing_warning_message(healthy_report):
    decision = PolicyEngine().evaluate(healthy_report)

    result = get_rule(decision, "drift.max_psi_warn")

    assert result.passed is True
    assert result.message == ("Maximum feature PSI is within the warning limit.")
    assert result.message not in decision.warnings


def test_exceeded_warning_message(healthy_report):
    healthy_report.drift.features[0].psi = 0.25

    decision = PolicyEngine().evaluate(healthy_report)

    result = get_rule(decision, "drift.max_psi_warn")

    assert result.passed is False
    assert result.message == ("Max feature PSI 0.250 exceeds warning 0.150.")
    assert decision.warnings == [result.message]
    assert decision.failures == []


@pytest.mark.parametrize("strict", [False, True])
def test_critical_failure_preserved(healthy_report, strict):
    healthy_report.drift.features[0].psi = 0.40

    decision = PolicyEngine().evaluate(
        healthy_report,
        strict_warnings=strict,
    )

    failure = get_rule(decision, "drift.max_psi_fail")

    assert failure.passed is False
    assert failure.action == "fail"
    assert failure.message == ("Max feature PSI 0.400 exceeds 0.300.")
    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1
    assert decision.passed is False
    assert failure.message in decision.failures


def test_critical_failure_also_records_warning(healthy_report):
    healthy_report.drift.features[0].psi = 0.40

    decision = PolicyEngine().evaluate(healthy_report)

    warning = get_rule(decision, "drift.max_psi_warn")
    failure = get_rule(decision, "drift.max_psi_fail")

    assert warning.passed is False
    assert failure.passed is False
    assert decision.warnings == [warning.message]
    assert decision.failures == [failure.message]
    assert decision.status == GateStatus.FAIL


def test_empty_features_preserve_existing_behavior(healthy_report):
    healthy_report.drift.features = []

    decision = PolicyEngine().evaluate(healthy_report)

    warning = get_rule(decision, "drift.max_psi_warn")
    failure = get_rule(decision, "drift.max_psi_fail")

    assert warning.actual_value == 0.0
    assert failure.actual_value == 0.0
    assert warning.passed is True
    assert failure.passed is True
    assert decision.status == GateStatus.PASS


def test_custom_psi_rule_preserved(healthy_report):
    healthy_report.drift.features[0].psi = 0.12

    policy = ReliabilityPolicy(
        custom_rules=[
            PolicyRule(
                id="custom_max_psi",
                metric="drift.max_psi",
                operator="lte",
                threshold=0.10,
                action="fail",
                description="Custom PSI limit exceeded.",
            )
        ]
    )

    decision = PolicyEngine().evaluate(
        healthy_report,
        policy,
    )

    custom = get_rule(decision, "custom_max_psi")

    assert custom.actual_value == pytest.approx(0.12)
    assert custom.threshold == pytest.approx(0.10)
    assert custom.passed is False
    assert custom.message == "Custom PSI limit exceeded."
    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1


def test_strict_warning_does_not_create_blocking_failure_record(
    healthy_report,
):
    healthy_report.drift.features[0].psi = 0.25

    decision = PolicyEngine().evaluate(
        healthy_report,
        strict_warnings=True,
    )

    warning = get_rule(decision, "drift.max_psi_warn")

    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1
    assert decision.passed is False
    assert decision.failures == []
    assert decision.warnings == [warning.message]


def test_warning_metadata_serialization(healthy_report):
    healthy_report.drift.features[0].psi = 0.25

    decision = PolicyEngine().evaluate(healthy_report)

    serialized = decision.model_dump(mode="json")

    result = next(
        item for item in serialized["evaluations"] if item["rule_id"] == "drift.max_psi_warn"
    )

    assert result["metric"] == "drift.max_psi"
    assert result["actual_value"] == pytest.approx(0.25)
    assert result["threshold"] == pytest.approx(0.15)
    assert result["operator"] == "lte"
    assert result["action"] == "warn"
    assert result["passed"] is False


def test_policy_evaluation_does_not_mutate_inputs(healthy_report):
    healthy_report.drift.features[0].psi = 0.25

    policy = ReliabilityPolicy()

    report_before = healthy_report.model_dump(mode="json")
    policy_before = policy.model_dump(mode="json")

    PolicyEngine().evaluate(healthy_report, policy)

    assert healthy_report.model_dump(mode="json") == report_before
    assert policy.model_dump(mode="json") == policy_before
