"""Regression coverage for PSI policy threshold validation."""

import json
import math

import pytest
import yaml
from pydantic import ValidationError

from sydrel.policy.schema import (
    DriftPolicyConfig,
    PolicyRule,
    ReliabilityPolicy,
)

WARN = "max_feature_psi_warn"
FAIL = "max_feature_psi_fail"

ROUTES = ("python", "nested", "yaml", "json")

VALID_CASES = [
    pytest.param({}, id="defaults"),
    pytest.param(
        {WARN: 0.10, FAIL: 0.40},
        id="valid",
    ),
    pytest.param(
        {WARN: 0.20, FAIL: 0.20},
        id="equal",
    ),
    pytest.param(
        {WARN: 0.0, FAIL: 0.30},
        id="zero-warning",
    ),
    pytest.param(
        {WARN: 0.0, FAIL: 0.0},
        id="both-zero",
    ),
    pytest.param(
        {WARN: 1.0, FAIL: 2.0},
        id="large-thresholds",
    ),
    pytest.param(
        {WARN: "0.15", FAIL: "0.30"},
        id="numeric-strings",
    ),
]

INVALID_CASES = [
    pytest.param(
        {WARN: 0.30, FAIL: 0.15},
        id="inverted",
    ),
    pytest.param(
        {WARN: -0.10},
        id="negative-warning",
    ),
    pytest.param(
        {FAIL: -0.30},
        id="negative-failure",
    ),
    pytest.param(
        {WARN: -0.30, FAIL: -0.10},
        id="both-negative",
    ),
    pytest.param(
        {WARN: float("nan")},
        id="nan-warning",
    ),
    pytest.param(
        {FAIL: float("nan")},
        id="nan-failure",
    ),
    pytest.param(
        {WARN: float("inf")},
        id="positive-infinity-warning",
    ),
    pytest.param(
        {FAIL: float("inf")},
        id="positive-infinity-failure",
    ),
    pytest.param(
        {WARN: float("-inf")},
        id="negative-infinity-warning",
    ),
    pytest.param(
        {FAIL: float("-inf")},
        id="negative-infinity-failure",
    ),
    pytest.param(
        {WARN: 0.40},
        id="warning-conflicts-with-default",
    ),
    pytest.param(
        {FAIL: 0.05},
        id="failure-conflicts-with-default",
    ),
    pytest.param(
        {WARN: None},
        id="null-warning",
    ),
    pytest.param(
        {FAIL: None},
        id="null-failure",
    ),
    pytest.param(
        {WARN: "invalid"},
        id="invalid-string",
    ),
]


def _load_config(route, values):
    if route == "python":
        return DriftPolicyConfig(**values)

    if route == "nested":
        return ReliabilityPolicy.model_validate({"drift": values}).drift

    if route == "yaml":
        return ReliabilityPolicy.from_yaml_text(yaml.safe_dump({"drift": values})).drift

    if route == "json":
        if any(isinstance(value, float) and not math.isfinite(value) for value in values.values()):
            pytest.skip("Non-finite JSON numbers are not standard JSON.")

        return ReliabilityPolicy.model_validate_json(
            json.dumps(
                {"drift": values},
                allow_nan=False,
            )
        ).drift

    raise AssertionError(f"Unexpected loading route: {route}")


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("values", VALID_CASES)
def test_valid_psi_thresholds_remain_accepted(route, values):
    config = _load_config(route, values)

    assert config.max_feature_psi_warn == float(values.get(WARN, 0.15))

    assert config.max_feature_psi_fail == float(values.get(FAIL, 0.30))

    assert math.isfinite(config.max_feature_psi_warn)
    assert math.isfinite(config.max_feature_psi_fail)

    assert 0.0 <= config.max_feature_psi_warn <= config.max_feature_psi_fail

    assert config.max_drift_score_warn == 0.20
    assert config.max_drift_score_fail == 0.50


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("values", INVALID_CASES)
def test_rejects_invalid_psi_thresholds(route, values):
    with pytest.raises(ValidationError):
        _load_config(route, values)


def test_policy_serialization_and_custom_rule_preserved():
    policy = ReliabilityPolicy(
        name="psi-validation-compatibility",
        drift=DriftPolicyConfig(
            max_drift_score_warn=0.25,
            max_drift_score_fail=0.60,
            max_feature_psi_warn=0.10,
            max_feature_psi_fail=0.40,
        ),
        custom_rules=[
            PolicyRule(
                id="signed-delta-check",
                metric="delta.accuracy",
                operator="gte",
                threshold=-0.05,
                action="warn",
                description="Preserve signed accuracy delta.",
                enabled=True,
            )
        ],
    )

    expected = policy.model_dump(mode="json")

    yaml_result = ReliabilityPolicy.from_yaml_text(policy.to_yaml())

    json_result = ReliabilityPolicy.model_validate_json(policy.model_dump_json())

    assert yaml_result.model_dump(mode="json") == expected
    assert json_result.model_dump(mode="json") == expected

    assert yaml_result.custom_rules[0].threshold == -0.05
    assert json_result.custom_rules[0].description == ("Preserve signed accuracy delta.")
