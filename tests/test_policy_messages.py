"""Regression tests for outcome-aware policy evaluation messages."""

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
        model_name="policy-message-test",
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


@pytest.mark.parametrize(
    ("rule_id", "expected_message"),
    [
        ("health.min_fail", "meets"),
        ("health.min_warn", "meets"),
        ("quality.schema_valid", "passed"),
        ("quality.max_failure_fail", "within"),
        ("quality.max_failure_warn", "within"),
        ("drift.max_score_fail", "within"),
        ("drift.max_score_warn", "within"),
        ("drift.max_psi_fail", "within"),
        ("confidence.min_fail", "meets"),
        ("confidence.min_warn", "meets"),
    ],
)
def test_passing_builtin_rule_message(
    healthy_report,
    rule_id,
    expected_message,
):
    decision = PolicyEngine().evaluate(healthy_report)

    evaluations = {evaluation.rule_id: evaluation for evaluation in decision.evaluations}

    result = evaluations[rule_id]

    assert result.passed is True
    assert expected_message in result.message.lower()


def test_passing_optional_performance_messages(healthy_report):
    policy = ReliabilityPolicy()
    policy.performance.min_accuracy_fail = 0.80

    healthy_report.performance.metrics["accuracy"] = 0.95
    healthy_report.performance.baseline_deltas["accuracy"] = -0.01
    healthy_report.performance.calibration_metrics["ece"] = 0.02

    decision = PolicyEngine().evaluate(
        healthy_report,
        policy,
    )

    evaluations = {evaluation.rule_id: evaluation for evaluation in decision.evaluations}

    expected = {
        "performance.min_accuracy": "meets",
        "performance.max_accuracy_drop": "within",
        "calibration.max_ece": "within",
    }

    for rule_id, message in expected.items():
        result = evaluations[rule_id]

        assert result.passed is True
        assert message in result.message.lower()


def test_health_boundary_message(healthy_report):
    healthy_report.health_score = 50.0

    decision = PolicyEngine().evaluate(healthy_report)

    result = next(
        evaluation for evaluation in decision.evaluations if evaluation.rule_id == "health.min_fail"
    )

    assert result.passed is True
    assert "meets" in result.message.lower()


def test_failed_health_message_is_preserved(healthy_report):
    healthy_report.health_score = 40.0

    decision = PolicyEngine().evaluate(healthy_report)

    result = next(
        evaluation for evaluation in decision.evaluations if evaluation.rule_id == "health.min_fail"
    )

    assert result.passed is False
    assert "below critical floor" in result.message.lower()
    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1


def test_failed_schema_message_is_preserved(healthy_report):
    healthy_report.quality.schema_valid = False

    decision = PolicyEngine().evaluate(healthy_report)

    result = next(
        evaluation
        for evaluation in decision.evaluations
        if evaluation.rule_id == "quality.schema_valid"
    )

    assert result.passed is False
    assert result.message == ("Input batch failed required schema validation.")
    assert decision.status == GateStatus.FAIL


@pytest.mark.parametrize(
    ("score", "strict", "expected_status", "expected_exit"),
    [
        (95.0, False, GateStatus.PASS, 0),
        (95.0, True, GateStatus.PASS, 0),
        (70.0, False, GateStatus.WARN, 0),
        (70.0, True, GateStatus.FAIL, 1),
        (40.0, False, GateStatus.FAIL, 1),
        (40.0, True, GateStatus.FAIL, 1),
    ],
)
def test_gate_behavior_remains_unchanged(
    healthy_report,
    score,
    strict,
    expected_status,
    expected_exit,
):
    healthy_report.health_score = score

    decision = PolicyEngine().evaluate(
        healthy_report,
        strict_warnings=strict,
    )

    assert decision.status == expected_status
    assert decision.exit_code == expected_exit
    assert decision.passed is (expected_exit == 0)


def test_custom_rule_description_is_preserved(healthy_report):
    description = "Project-specific health requirement."

    policy = ReliabilityPolicy(
        custom_rules=[
            PolicyRule(
                id="custom_health",
                metric="health.score",
                operator="gte",
                threshold=90.0,
                action="fail",
                description=description,
            )
        ]
    )

    decision = PolicyEngine().evaluate(
        healthy_report,
        policy,
    )

    result = next(
        evaluation for evaluation in decision.evaluations if evaluation.rule_id == "custom_health"
    )

    assert result.passed is True
    assert description in result.message
