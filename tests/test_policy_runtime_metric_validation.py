"""Regression coverage for invalid runtime evidence."""

import pytest

from sydrel.core.types import GateStatus, HealthReport
from sydrel.policy.engine import PolicyEngine
from sydrel.policy.schema import ReliabilityPolicy


def _payload():
    return {
        "health_score": 95.0,
        "status": "healthy",
        "drift": {
            "features": [
                {"feature": "a", "dtype": "numeric", "method": "ks", "psi": 0.0},
                {"feature": "b", "dtype": "numeric", "method": "ks", "psi": 0.0},
            ],
        },
        "quality": {},
        "performance": {
            "metrics": {"accuracy": 0.95, "f1": 0.95},
            "confidence_metrics": {"avg_confidence": 0.95},
            "calibration_metrics": {"ece": 0.02},
            "baseline_deltas": {"accuracy": 0.0},
        },
    }


def _report(path, value):
    payload = _payload()
    target = payload

    for key in path[:-1]:
        target = target[key]

    target[path[-1]] = value
    return HealthReport.model_validate(payload)


def _policy(*, custom=None, performance=None):
    return ReliabilityPolicy.model_validate(
        {
            "performance": ({"min_accuracy_fail": 0.8} if performance is None else performance),
            "custom_rules": [] if custom is None else [custom],
        }
    )


def _rule(metric, operator="gte", threshold=0.8, action="fail", enabled=True):
    return {
        "id": "runtime-audit-rule",
        "metric": metric,
        "operator": operator,
        "threshold": threshold,
        "action": action,
        "enabled": enabled,
    }


def _assert_invalid(gate, metric):
    assert gate.status == GateStatus.FAIL
    assert gate.passed is False
    assert gate.exit_code == 1
    assert not gate.warnings
    assert len(gate.evaluations) == 1

    evidence = gate.evaluations[0]

    assert evidence.rule_id == f"input.valid.{metric}"
    assert evidence.metric == metric
    assert evidence.operator == "eq"
    assert evidence.actual_value is False
    assert evidence.threshold is True
    assert evidence.passed is False
    assert evidence.action == "fail"
    assert "Invalid runtime metric" in evidence.message
    assert gate.failures == [evidence.message]


NAN = float("nan")
INF = float("inf")

CASES = (
    [
        (path, value, metric, False)
        for path, metric in [
            (("performance", "confidence_metrics", "avg_confidence"), "confidence.avg_confidence"),
            (("performance", "metrics", "accuracy"), "performance.accuracy"),
            (("performance", "calibration_metrics", "ece"), "calibration.ece"),
        ]
        for value in (-0.1, 1.1, NAN, INF, -INF)
    ]
    + [
        (("performance", "baseline_deltas", "accuracy"), value, "delta.accuracy", False)
        for value in (NAN, INF, -INF, -1.1, 1.1)
    ]
    + [
        (("drift", "features", index, "psi"), value, f"feature.{name}.psi", False)
        for index, name in enumerate(("a", "b"))
        for value in (-0.1, NAN, INF, -INF)
    ]
    + [
        (("performance", "metrics", "f1"), value, "performance.f1", True)
        for value in (NAN, INF, -INF)
    ]
)


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("path,value,metric,custom", CASES)
def test_invalid_runtime_metric_blocks_gate(path, value, metric, custom, strict):
    policy = _policy(custom=_rule(metric) if custom else None)
    gate = PolicyEngine().evaluate(
        _report(path, value),
        policy,
        strict_warnings=strict,
    )
    _assert_invalid(gate, metric)


@pytest.mark.parametrize(
    "path,value,expected",
    [
        (("performance", "confidence_metrics", "avg_confidence"), 0.0, GateStatus.FAIL),
        (("performance", "confidence_metrics", "avg_confidence"), 1.0, GateStatus.PASS),
        (("performance", "metrics", "accuracy"), 0.8, GateStatus.PASS),
        (("performance", "metrics", "accuracy"), 1.0, GateStatus.PASS),
        (("performance", "calibration_metrics", "ece"), 0.0, GateStatus.PASS),
        (("performance", "calibration_metrics", "ece"), 1.0, GateStatus.WARN),
        (("performance", "baseline_deltas", "accuracy"), -1.0, GateStatus.FAIL),
        (("performance", "baseline_deltas", "accuracy"), 1.0, GateStatus.PASS),
        (("drift", "features", 0, "psi"), 0.0, GateStatus.PASS),
        (("drift", "features", 0, "psi"), 2.5, GateStatus.FAIL),
    ],
)
def test_valid_values_keep_policy_semantics(path, value, expected):
    report = _report(path, value)
    gate = PolicyEngine().evaluate(report, _policy())

    assert gate.status == expected
    assert not any(e.rule_id.startswith("input.valid.") for e in gate.evaluations)

    strict = PolicyEngine().evaluate(
        report,
        _policy(),
        strict_warnings=True,
    )

    assert strict.status == (GateStatus.FAIL if expected == GateStatus.WARN else expected)


def test_missing_optional_metrics_remain_optional():
    payload = _payload()

    for name in (
        "metrics",
        "confidence_metrics",
        "calibration_metrics",
        "baseline_deltas",
    ):
        payload["performance"][name] = {}

    gate = PolicyEngine().evaluate(
        HealthReport.model_validate(payload),
        _policy(),
    )
    assert gate.status == GateStatus.PASS


def test_unused_metrics_and_disabled_custom_rule_are_ignored():
    payload = _payload()

    payload["performance"]["metrics"] = {"accuracy": INF, "f1": INF}
    payload["performance"]["baseline_deltas"] = {"accuracy": INF}
    payload["performance"]["calibration_metrics"] = {"ece": -INF}

    policy = _policy(
        performance={
            "min_accuracy_fail": None,
            "max_accuracy_drop_fail": None,
            "max_ece_warn": None,
        },
        custom=_rule("performance.f1", enabled=False),
    )

    gate = PolicyEngine().evaluate(
        HealthReport.model_validate(payload),
        policy,
    )
    assert gate.status == GateStatus.PASS


@pytest.mark.parametrize(
    "path,value,metric,operator",
    [
        (("performance", "metrics", "accuracy"), 1.1, "performance.accuracy", "gte"),
        (("performance", "baseline_deltas", "accuracy"), 1.1, "delta.accuracy", "gte"),
        (("performance", "calibration_metrics", "ece"), -0.1, "calibration.ece", "lte"),
    ],
)
def test_known_metric_used_only_by_custom_rule(path, value, metric, operator):
    policy = _policy(
        performance={
            "min_accuracy_fail": None,
            "max_accuracy_drop_fail": None,
            "max_ece_warn": None,
        },
        custom=_rule(metric, operator=operator),
    )

    gate = PolicyEngine().evaluate(_report(path, value), policy)
    _assert_invalid(gate, metric)


@pytest.mark.parametrize("strict", [False, True])
def test_invalid_custom_warn_evidence_is_blocking(strict):
    report = _report(("performance", "metrics", "f1"), INF)
    policy = _policy(custom=_rule("performance.f1", action="warn"))

    gate = PolicyEngine().evaluate(
        report,
        policy,
        strict_warnings=strict,
    )

    _assert_invalid(gate, "performance.f1")


@pytest.mark.parametrize("value", [-12.0, 150.0])
def test_finite_custom_metrics_are_not_universally_bounded(value):
    report = _report(("performance", "metrics", "custom"), value)
    policy = _policy(custom=_rule("performance.custom", threshold=-20.0))

    assert PolicyEngine().evaluate(report, policy).status == GateStatus.PASS


def test_multiple_invalid_builtin_metrics_are_reported():
    payload = _payload()

    payload["drift"]["features"][1]["psi"] = NAN
    payload["performance"]["confidence_metrics"]["avg_confidence"] = INF

    gate = PolicyEngine().evaluate(
        HealthReport.model_validate(payload),
        _policy(),
    )

    assert gate.status == GateStatus.FAIL
    assert {e.metric for e in gate.evaluations} == {
        "feature.b.psi",
        "confidence.avg_confidence",
    }
    assert len(gate.failures) == 2
