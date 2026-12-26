"""Regression coverage for built-in policy threshold validation."""

import json
import math

import pytest
import yaml
from pydantic import ValidationError

from sydrel.policy.schema import (
    DriftPolicyConfig,
    HealthPolicyConfig,
    PerformancePolicyConfig,
    PolicyRule,
    QualityPolicyConfig,
    ReliabilityPolicy,
)

CONFIG_CLASSES = {
    "health": HealthPolicyConfig,
    "drift": DriftPolicyConfig,
    "quality": QualityPolicyConfig,
    "performance": PerformancePolicyConfig,
}


DEFAULTS = {
    "health": {
        "min_score_warn": 80.0,
        "min_score_fail": 50.0,
    },
    "drift": {
        "max_drift_score_warn": 0.20,
        "max_drift_score_fail": 0.50,
        "max_feature_psi_warn": 0.15,
        "max_feature_psi_fail": 0.30,
    },
    "quality": {
        "require_valid_schema": True,
        "fail_on_critical": True,
        "max_failure_score_warn": 0.10,
        "max_failure_score_fail": 0.30,
    },
    "performance": {
        "min_avg_confidence_warn": 0.65,
        "min_avg_confidence_fail": 0.50,
        "min_accuracy_fail": None,
        "max_accuracy_drop_fail": 0.05,
        "max_ece_warn": 0.10,
    },
}


FIELDS = [
    ("health", "min_score_warn", 100.0, False),
    ("health", "min_score_fail", 100.0, False),
    ("drift", "max_drift_score_warn", 1.0, False),
    ("drift", "max_drift_score_fail", 1.0, False),
    ("quality", "max_failure_score_warn", 1.0, False),
    ("quality", "max_failure_score_fail", 1.0, False),
    ("performance", "min_avg_confidence_warn", 1.0, False),
    ("performance", "min_avg_confidence_fail", 1.0, False),
    ("performance", "min_accuracy_fail", 1.0, True),
    ("performance", "max_accuracy_drop_fail", 1.0, True),
    ("performance", "max_ece_warn", 1.0, True),
]


# Each tuple describes the lower and upper threshold.
PAIRS = [
    (
        "health",
        "min_score_fail",
        "min_score_warn",
        100.0,
    ),
    (
        "drift",
        "max_drift_score_warn",
        "max_drift_score_fail",
        1.0,
    ),
    (
        "quality",
        "max_failure_score_warn",
        "max_failure_score_fail",
        1.0,
    ),
    (
        "performance",
        "min_avg_confidence_fail",
        "min_avg_confidence_warn",
        1.0,
    ),
]


ROUTES = ("python", "nested", "yaml", "json")


def load_config(route, group, values):
    """Load the same configuration through public loading routes."""

    if route == "python":
        return CONFIG_CLASSES[group](**values)

    if route == "nested":
        policy = ReliabilityPolicy.model_validate({group: values})
        return getattr(policy, group)

    if route == "yaml":
        policy = ReliabilityPolicy.from_yaml_text(yaml.safe_dump({group: values}))
        return getattr(policy, group)

    if route == "json":
        policy = ReliabilityPolicy.model_validate_json(
            json.dumps(
                {group: values},
                allow_nan=False,
            )
        )
        return getattr(policy, group)

    raise AssertionError(f"Unknown loading route: {route}")


def isolated_values(group, field, value):
    """Avoid unrelated ordering conflicts in field-level tests."""

    values = {field: value}

    for pair_group, lower, upper, maximum in PAIRS:
        if pair_group != group:
            continue

        if field == lower:
            values[upper] = maximum
        elif field == upper:
            values[lower] = 0.0

    return values


def build_cases():
    """Construct the complete deterministic threshold matrix."""

    cases = []

    def add(group, label, values, accepted):
        for route in ROUTES:
            marks = []

            if route == "json" and any(
                isinstance(value, float) and not math.isfinite(value) for value in values.values()
            ):
                marks.append(pytest.mark.skip(reason="Non-finite numbers are not valid JSON."))

            outcome = "valid" if accepted else "invalid"

            cases.append(
                pytest.param(
                    route,
                    group,
                    values,
                    accepted,
                    id=f"{outcome}-{group}-{label}-{route}",
                    marks=marks,
                )
            )

    # Verify all default configurations.
    for group in CONFIG_CLASSES:
        add(group, "defaults", {}, True)

    # Check each numerical field independently.
    for group, field, maximum, optional in FIELDS:
        field_cases = [
            ("zero", 0.0, True),
            ("midpoint", maximum / 2, True),
            ("upper-boundary", maximum, True),
            ("numeric-string", str(maximum / 2), True),
            ("negative", -0.01, False),
            ("above-upper-boundary", maximum + 0.01, False),
            ("nan", float("nan"), False),
            ("positive-infinity", float("inf"), False),
            ("negative-infinity", float("-inf"), False),
            ("null", None, optional),
            ("invalid-string", "invalid", False),
        ]

        for label, value, accepted in field_cases:
            # Preserve all existing finite accuracy-drop thresholds.
            # A negative limit may intentionally require improvement.
            if field == "max_accuracy_drop_fail" and label in (
                "negative",
                "above-upper-boundary",
            ):
                accepted = True

            add(
                group,
                f"{field}-{label}",
                isolated_values(group, field, value),
                accepted,
            )

        if field == "max_accuracy_drop_fail":
            for index, value in enumerate((-1.1, -1.0, -0.05, 1.5, 2.0)):
                add(
                    group,
                    f"{field}-signed-compatibility-{index}",
                    {field: value},
                    True,
                )

    # Check warning/failure relationships.
    for group, lower, upper, maximum in PAIRS:
        default_lower = DEFAULTS[group][lower]
        default_upper = DEFAULTS[group][upper]

        ordering_cases = [
            (
                "ordered",
                {
                    lower: maximum * 0.25,
                    upper: maximum * 0.75,
                },
                True,
            ),
            (
                "equal",
                {
                    lower: maximum * 0.50,
                    upper: maximum * 0.50,
                },
                True,
            ),
            (
                "both-zero",
                {
                    lower: 0.0,
                    upper: 0.0,
                },
                True,
            ),
            (
                "both-maximum",
                {
                    lower: maximum,
                    upper: maximum,
                },
                True,
            ),
            (
                "inverted",
                {
                    lower: maximum * 0.75,
                    upper: maximum * 0.25,
                },
                False,
            ),
            (
                "partial-lower-conflict",
                {
                    lower: (default_upper + maximum) / 2,
                },
                False,
            ),
            (
                "partial-upper-conflict",
                {
                    upper: default_lower / 2,
                },
                False,
            ),
        ]

        for label, values, accepted in ordering_cases:
            add(group, label, values, accepted)

    return cases


@pytest.mark.parametrize(
    ("route", "group", "values", "accepted"),
    build_cases(),
)
def test_threshold_validation(route, group, values, accepted):
    """Reject invalid thresholds and preserve valid configurations."""

    if not accepted:
        with pytest.raises(ValidationError):
            load_config(route, group, values)
        return

    config = load_config(route, group, values)

    expected = DEFAULTS[group] | values

    for field, value in values.items():
        if isinstance(value, str):
            expected[field] = float(value)

    assert config.model_dump() == expected


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize(
    "threshold",
    [-100.0, -0.05, 0.0, 1.0, 100.0],
)
def test_custom_rules_and_psi_compatibility(route, threshold):
    """Preserve custom rules and the existing PSI validation contract."""

    rule_payload = {
        "id": "custom_signed_accuracy_delta",
        "metric": "delta.accuracy",
        "operator": "gte",
        "threshold": threshold,
        "action": "warn",
        "description": "Preserve signed custom thresholds.",
        "enabled": threshold != 0.0,
    }

    drift_payload = {
        "max_drift_score_warn": 0.25,
        "max_drift_score_fail": 0.60,
        "max_feature_psi_warn": 1.20,
        "max_feature_psi_fail": 2.50,
    }

    payload = {
        "drift": drift_payload,
        "custom_rules": [rule_payload],
    }

    if route == "python":
        policy = ReliabilityPolicy(
            drift=DriftPolicyConfig(**drift_payload),
            custom_rules=[PolicyRule(**rule_payload)],
        )

    elif route == "nested":
        policy = ReliabilityPolicy.model_validate(payload)

    elif route == "yaml":
        policy = ReliabilityPolicy.from_yaml_text(yaml.safe_dump(payload))

    else:
        policy = ReliabilityPolicy.model_validate_json(json.dumps(payload, allow_nan=False))

    assert policy.drift.model_dump() == drift_payload
    assert len(policy.custom_rules) == 1

    assert policy.custom_rules[0].model_dump() == rule_payload

    assert policy.health.model_dump() == DEFAULTS["health"]
    assert policy.quality.model_dump() == DEFAULTS["quality"]
    assert policy.performance.model_dump() == DEFAULTS["performance"]

    # Verify that serialization preserves the configuration.
    assert ReliabilityPolicy.from_yaml_text(policy.to_yaml()).model_dump() == policy.model_dump()

    assert (
        ReliabilityPolicy.model_validate_json(policy.model_dump_json()).model_dump()
        == policy.model_dump()
    )
