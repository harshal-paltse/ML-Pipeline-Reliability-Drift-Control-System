"""Regression tests for unavailable custom policy metrics."""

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
from sydrel.policy.engine import _extract_metric_map

MISSING_METRICS = [
    "performance.accuracy",
    "performance.f1",
    "delta.accuracy",
    "calibration.ece",
    "feature.unknown_feature.psi",
    "performance.accuraccy",
]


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
        model_name="missing-metric-test",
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

    report.performance.metrics.clear()
    report.performance.baseline_deltas.clear()
    report.performance.calibration_metrics.clear()
    report.performance.confidence_metrics["avg_confidence"] = 0.95
    report.performance.labeled_count = 0

    assert len(report.drift.features) == 2

    for feature in report.drift.features:
        feature.psi = 0.0

    baseline = PolicyEngine().evaluate(report)

    assert baseline.status == GateStatus.PASS
    assert baseline.failures == []
    assert baseline.warnings == []

    metrics = _extract_metric_map(report)

    for metric in MISSING_METRICS:
        assert metric not in metrics

    return report


def _rule(
    metric="performance.accuracy",
    action="fail",
    **kwargs,
):
    values = {
        "id": "custom_test_rule",
        "metric": metric,
        "operator": "gte",
        "threshold": 0.90,
        "action": action,
    }
    values.update(kwargs)

    return PolicyRule(**values)


def _evaluate(report, *rules, strict=False):
    policy = ReliabilityPolicy(custom_rules=list(rules))

    return PolicyEngine().evaluate(
        report,
        policy,
        strict_warnings=strict,
    )


def _evaluation(decision, rule_id="custom_test_rule"):
    matches = [item for item in decision.evaluations if item.rule_id == rule_id]

    assert len(matches) == 1

    return matches[0]


def _missing_message(rule):
    return f"Custom rule '{rule.id}': metric '{rule.metric}' is unavailable."


@pytest.mark.parametrize("metric", MISSING_METRICS)
@pytest.mark.parametrize("action", ["warn", "fail"])
@pytest.mark.parametrize("strict", [False, True])
def test_missing_metric_respects_rule_action(
    healthy_report,
    metric,
    action,
    strict,
):
    rule = _rule(metric=metric, action=action)

    decision = _evaluate(
        healthy_report,
        rule,
        strict=strict,
    )

    blocking = action == "fail" or strict

    expected = GateStatus.FAIL if blocking else GateStatus.WARN

    assert decision.status == expected
    assert decision.exit_code == int(blocking)
    assert decision.passed is not blocking

    evaluation = _evaluation(decision)

    assert evaluation.actual_value is None
    assert evaluation.passed is False

    if action == "fail":
        assert decision.failures == [_missing_message(rule)]
        assert decision.warnings == []
    else:
        assert decision.failures == []
        assert decision.warnings == [_missing_message(rule)]


@pytest.mark.parametrize(
    "threshold,action,strict,expected,exit_code,passed",
    [
        (90.0, "fail", False, GateStatus.PASS, 0, True),
        (99.0, "fail", False, GateStatus.FAIL, 1, False),
        (99.0, "warn", False, GateStatus.WARN, 0, False),
        (99.0, "warn", True, GateStatus.FAIL, 1, False),
    ],
)
def test_available_metric_behavior_unchanged(
    healthy_report,
    threshold,
    action,
    strict,
    expected,
    exit_code,
    passed,
):
    rule = _rule(
        metric="health.score",
        action=action,
        threshold=threshold,
    )

    decision = _evaluate(
        healthy_report,
        rule,
        strict=strict,
    )

    evaluation = _evaluation(decision)

    assert decision.status == expected
    assert decision.exit_code == exit_code
    assert evaluation.actual_value == 95.0
    assert evaluation.passed is passed

    assert evaluation.message == (f"health.score (95) gte {threshold}")


@pytest.mark.parametrize(
    "metric",
    ["health.score", "performance.accuracy"],
)
@pytest.mark.parametrize("strict", [False, True])
def test_disabled_rules_remain_skipped(
    healthy_report,
    metric,
    strict,
):
    rule = _rule(
        metric=metric,
        enabled=False,
        threshold=100.0,
    )

    decision = _evaluate(
        healthy_report,
        rule,
        strict=strict,
    )

    assert decision.status == GateStatus.PASS
    assert decision.exit_code == 0
    assert decision.failures == []
    assert decision.warnings == []

    assert all(item.rule_id != rule.id for item in decision.evaluations)


@pytest.mark.parametrize(
    "metric",
    ["drift.max_psi", "performance.labeled_count"],
)
def test_zero_value_is_not_missing(
    healthy_report,
    metric,
):
    rule = _rule(
        metric=metric,
        operator="eq",
        threshold=0.0,
    )

    decision = _evaluate(healthy_report, rule)
    evaluation = _evaluation(decision)

    assert decision.status == GateStatus.PASS
    assert evaluation.actual_value == 0.0
    assert evaluation.passed is True


@pytest.mark.parametrize("action", ["warn", "fail"])
def test_missing_metric_evaluation_metadata(
    healthy_report,
    action,
):
    rule = _rule(
        action=action,
        operator="lte",
        threshold=0.25,
    )

    decision = _evaluate(healthy_report, rule)
    evaluation = _evaluation(decision)

    assert evaluation.rule_id == rule.id
    assert evaluation.metric == rule.metric
    assert evaluation.operator == rule.operator
    assert evaluation.threshold == rule.threshold
    assert evaluation.action == rule.action
    assert evaluation.actual_value is None
    assert evaluation.passed is False
    assert evaluation.message == _missing_message(rule)


@pytest.mark.parametrize("available", [False, True])
def test_custom_description_handling(
    healthy_report,
    available,
):
    description = "Model reliability requirement"

    rule = _rule(
        metric=("health.score" if available else "performance.accuracy"),
        description=description,
    )

    decision = _evaluate(healthy_report, rule)
    evaluation = _evaluation(decision)

    expected = description if available else _missing_message(rule)

    assert evaluation.message == expected


@pytest.mark.parametrize("missing_action", ["warn", "fail"])
@pytest.mark.parametrize("strict", [False, True])
def test_mixed_rule_aggregation(
    healthy_report,
    missing_action,
    strict,
):
    passing = _rule(
        id="available_pass",
        metric="health.score",
        threshold=90.0,
    )

    missing = _rule(
        id="missing_accuracy",
        action=missing_action,
    )

    warning = _rule(
        id="available_warning",
        metric="health.score",
        threshold=99.0,
        action="warn",
    )

    decision = _evaluate(
        healthy_report,
        passing,
        missing,
        warning,
        strict=strict,
    )

    custom = [
        item
        for item in decision.evaluations
        if item.rule_id
        in {
            passing.id,
            missing.id,
            warning.id,
        }
    ]

    assert [item.rule_id for item in custom] == [
        passing.id,
        missing.id,
        warning.id,
    ]

    assert [item.passed for item in custom] == [
        True,
        False,
        False,
    ]

    assert custom[1].actual_value is None

    expected = GateStatus.FAIL if missing_action == "fail" or strict else GateStatus.WARN

    assert decision.status == expected
    assert decision.exit_code == int(expected == GateStatus.FAIL)

    if missing_action == "fail":
        assert decision.failures == [_missing_message(missing)]
        assert decision.warnings == [custom[2].message]
    else:
        assert decision.failures == []
        assert decision.warnings == [
            _missing_message(missing),
            custom[2].message,
        ]


@pytest.mark.parametrize("action", ["warn", "fail"])
def test_missing_metric_json_serialization(
    healthy_report,
    action,
):
    rule = _rule(action=action)

    decision = _evaluate(healthy_report, rule)
    payload = json.loads(decision.model_dump_json())

    matches = [item for item in payload["evaluations"] if item["rule_id"] == rule.id]

    assert len(matches) == 1

    evaluation = matches[0]

    assert evaluation["actual_value"] is None
    assert evaluation["passed"] is False
    assert evaluation["action"] == action
    assert evaluation["metric"] == rule.metric
    assert evaluation["message"] == _missing_message(rule)


@pytest.mark.parametrize("action", ["warn", "fail"])
def test_missing_metric_markdown_reporting(
    healthy_report,
    action,
):
    rule = _rule(action=action)

    baseline = PolicyEngine().evaluate(healthy_report)
    decision = _evaluate(healthy_report, rule)

    markdown = decision.to_markdown()

    status = "FAIL" if action == "fail" else "WARN"
    heading = "### Blocking Failures" if action == "fail" else "### Warnings"

    assert f"Sydrel Reliability Gate: **{status}**" in markdown
    assert heading in markdown
    assert _missing_message(rule) in markdown

    assert f"**Checks Run:** `{len(baseline.evaluations) + 1}`" in markdown


def test_default_action_blocks_missing_metric(
    healthy_report,
):
    rule = PolicyRule(
        id="default_action_rule",
        metric="performance.accuracy",
        operator="gte",
        threshold=0.90,
    )

    assert rule.action == "fail"

    decision = _evaluate(healthy_report, rule)

    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1
    assert decision.failures == [_missing_message(rule)]


def test_missing_metric_evaluation_does_not_mutate_inputs(
    healthy_report,
):
    policy = ReliabilityPolicy(
        custom_rules=[
            _rule(action="warn"),
            _rule(
                id="available_rule",
                metric="health.score",
                threshold=90.0,
            ),
        ]
    )

    report_before = healthy_report.model_dump_json()
    policy_before = policy.model_dump_json()

    PolicyEngine().evaluate(
        healthy_report,
        policy,
        strict_warnings=True,
    )

    assert healthy_report.model_dump_json() == report_before
    assert policy.model_dump_json() == policy_before


def test_missing_metric_yaml_roundtrip(
    healthy_report,
):
    original = ReliabilityPolicy(
        custom_rules=[
            _rule(action="fail"),
        ]
    )

    restored = ReliabilityPolicy.from_yaml_text(original.to_yaml())

    assert restored.model_dump() == original.model_dump()

    decision = PolicyEngine().evaluate(
        healthy_report,
        restored,
    )

    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1

    evaluation = _evaluation(decision)

    assert evaluation.actual_value is None
    assert evaluation.passed is False
