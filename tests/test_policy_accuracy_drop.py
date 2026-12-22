"""Regression tests for accuracy-drop policy evaluation metadata."""

import json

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

RULE_ID = "performance.max_accuracy_drop"
METRIC_ID = "performance.accuracy_drop"


@pytest.fixture
def healthy_report():
    rng = np.random.default_rng(42)

    data = pd.DataFrame(
        {
            "income": rng.normal(50000, 10000, 300),
            "credit_score": rng.normal(700, 50, 300),
        }
    )

    reference = build_reference_profile(
        data,
        model_name="accuracy-drop-test",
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

    for feature in report.drift.features:
        feature.psi = 0.0

    report.performance.confidence_metrics["avg_confidence"] = 0.95

    return report


def get_drop_evaluation(decision):
    return next(evaluation for evaluation in decision.evaluations if evaluation.rule_id == RULE_ID)


@pytest.mark.parametrize(
    ("delta", "expected_actual", "expected_passed"),
    [
        (-0.15, 0.15, False),
        (-0.02, 0.02, True),
        (-0.05, 0.05, True),
        (-0.0501, 0.0501, False),
        (-0.0499, 0.0499, True),
        (0.0, 0.0, True),
        (0.02, -0.02, True),
        (0.15, -0.15, True),
    ],
)
def test_accuracy_drop_actual_value(
    healthy_report,
    delta,
    expected_actual,
    expected_passed,
):
    healthy_report.performance.baseline_deltas["accuracy"] = delta

    decision = PolicyEngine().evaluate(healthy_report)
    result = get_drop_evaluation(decision)

    assert result.actual_value == pytest.approx(expected_actual)
    assert result.operator == "lte"
    assert result.threshold == pytest.approx(0.05)
    assert result.passed is expected_passed
    assert (result.actual_value <= result.threshold) is result.passed


def test_accuracy_drop_metric_identifier(healthy_report):
    healthy_report.performance.baseline_deltas["accuracy"] = -0.15

    decision = PolicyEngine().evaluate(healthy_report)
    result = get_drop_evaluation(decision)

    assert result.rule_id == RULE_ID
    assert result.metric == METRIC_ID


def test_accuracy_drop_json_metadata(healthy_report):
    healthy_report.performance.baseline_deltas["accuracy"] = -0.15

    decision = PolicyEngine().evaluate(healthy_report)

    payload = json.loads(decision.model_dump_json())

    result = next(
        evaluation for evaluation in payload["evaluations"] if evaluation["rule_id"] == RULE_ID
    )

    assert result["metric"] == METRIC_ID
    assert result["actual_value"] == pytest.approx(0.15)
    assert result["operator"] == "lte"
    assert result["threshold"] == pytest.approx(0.05)
    assert result["passed"] is False
    assert result["action"] == "fail"

    assert (result["actual_value"] <= result["threshold"]) is result["passed"]


def test_missing_accuracy_delta_skips_rule(healthy_report):
    healthy_report.performance.baseline_deltas.pop(
        "accuracy",
        None,
    )

    decision = PolicyEngine().evaluate(healthy_report)

    assert not any(evaluation.rule_id == RULE_ID for evaluation in decision.evaluations)

    assert decision.status == GateStatus.PASS


def test_disabled_accuracy_drop_threshold_skips_rule(healthy_report):
    healthy_report.performance.baseline_deltas["accuracy"] = -0.15

    policy = ReliabilityPolicy()
    policy.performance.max_accuracy_drop_fail = None

    decision = PolicyEngine().evaluate(healthy_report, policy)

    assert not any(evaluation.rule_id == RULE_ID for evaluation in decision.evaluations)

    assert decision.status == GateStatus.PASS


@pytest.mark.parametrize(
    ("delta", "expected_passed"),
    [
        (-0.15, False),
        (-0.02, True),
        (0.15, True),
    ],
)
def test_custom_signed_accuracy_delta_is_preserved(
    healthy_report,
    delta,
    expected_passed,
):
    healthy_report.performance.baseline_deltas["accuracy"] = delta

    policy = ReliabilityPolicy(
        custom_rules=[
            PolicyRule(
                id="custom_signed_accuracy_delta",
                metric="delta.accuracy",
                operator="gte",
                threshold=-0.05,
                action="fail",
            )
        ]
    )

    decision = PolicyEngine().evaluate(healthy_report, policy)

    result = next(
        evaluation
        for evaluation in decision.evaluations
        if evaluation.rule_id == "custom_signed_accuracy_delta"
    )

    assert result.metric == "delta.accuracy"
    assert result.actual_value == pytest.approx(delta)
    assert result.operator == "gte"
    assert result.threshold == pytest.approx(-0.05)
    assert result.passed is expected_passed


def test_accuracy_drop_does_not_mutate_report(healthy_report):
    healthy_report.performance.baseline_deltas["accuracy"] = -0.15

    original = healthy_report.model_dump(mode="json")

    PolicyEngine().evaluate(healthy_report)

    assert healthy_report.model_dump(mode="json") == original


@pytest.mark.parametrize(
    ("delta", "strict", "expected_status", "expected_exit"),
    [
        (-0.15, False, GateStatus.FAIL, 1),
        (-0.15, True, GateStatus.FAIL, 1),
        (-0.05, False, GateStatus.PASS, 0),
        (-0.05, True, GateStatus.PASS, 0),
        (0.15, False, GateStatus.PASS, 0),
        (0.15, True, GateStatus.PASS, 0),
    ],
)
def test_accuracy_drop_gate_behavior_is_preserved(
    healthy_report,
    delta,
    strict,
    expected_status,
    expected_exit,
):
    healthy_report.performance.baseline_deltas["accuracy"] = delta

    decision = PolicyEngine().evaluate(
        healthy_report,
        strict_warnings=strict,
    )

    assert decision.status == expected_status
    assert decision.exit_code == expected_exit
    assert decision.passed is (expected_exit == 0)


@pytest.mark.parametrize(
    ("delta", "expected_message"),
    [
        (-0.15, "Accuracy dropped by 0.150 (limit 0.050)."),
        (-0.02, "Accuracy drop is within the permitted limit."),
        (0.15, "Accuracy drop is within the permitted limit."),
    ],
)
def test_accuracy_drop_messages_are_preserved(
    healthy_report,
    delta,
    expected_message,
):
    healthy_report.performance.baseline_deltas["accuracy"] = delta

    decision = PolicyEngine().evaluate(healthy_report)
    result = get_drop_evaluation(decision)

    assert result.message == expected_message


@pytest.mark.parametrize(
    ("delta", "limit", "expected_passed"),
    [
        (-0.10, 0.10, True),
        (-0.1001, 0.10, False),
        (0.0, 0.0, True),
        (-0.0001, 0.0, False),
    ],
)
def test_custom_accuracy_drop_threshold_is_preserved(
    healthy_report,
    delta,
    limit,
    expected_passed,
):
    healthy_report.performance.baseline_deltas["accuracy"] = delta

    policy = ReliabilityPolicy()
    policy.performance.max_accuracy_drop_fail = limit

    decision = PolicyEngine().evaluate(healthy_report, policy)
    result = get_drop_evaluation(decision)

    assert result.threshold == pytest.approx(limit)
    assert result.passed is expected_passed
