"""Regression tests for the optional Evidently drift adapter."""

from copy import deepcopy
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from sydrel.adapters.evidently_adapter import (
    _parse_report,
    run_evidently_drift,
)


@pytest.fixture
def reference():
    return pd.DataFrame(
        {
            "income": np.arange(100, dtype=float),
            "credit_score": np.arange(600, 700, dtype=float),
        }
    )


def _report(scores):
    columns = ["income", "credit_score"]
    count = sum(score <= 0.05 for score in scores)

    return {
        "metrics": [
            {
                "config": {
                    "type": "evidently:metric_v2:DriftedColumnsCount",
                    "drift_share": 0.5,
                },
                "value": {
                    "count": count,
                    "share": count / len(columns),
                },
            },
            *[
                {
                    "config": {
                        "type": "evidently:metric_v2:ValueDrift",
                        "column": column,
                        "method": "K-S p_value",
                        "threshold": 0.05,
                    },
                    "value": score,
                }
                for column, score in zip(columns, scores, strict=True)
            ],
        ],
    }


@pytest.mark.parametrize(
    ("scores", "expected_share", "expected_drift"),
    [
        ([1.0, 1.0], 0.0, False),
        ([0.01, 0.80], 0.5, True),
        ([0.01, 0.02], 1.0, True),
        ([0.05, 0.05], 1.0, True),
    ],
)
def test_parse_valid_report(scores, expected_share, expected_drift):
    result = _parse_report(
        _report(scores),
        ["income", "credit_score"],
    )

    assert result["available"] is True
    assert result["engine"] == "evidently"
    assert result["dataset_drift"] == expected_share
    assert result["drift_detected"] is expected_drift
    assert result["dataset_threshold"] == 0.5


@pytest.mark.parametrize(
    "scenario",
    [
        "missing_metrics",
        "missing_dataset",
        "missing_column",
        "duplicate_column",
        "duplicate_dataset",
        "unsupported_method",
        "nan_score",
        "infinite_score",
        "invalid_score",
        "invalid_threshold",
        "invalid_share",
        "inconsistent_count",
        "inconsistent_share",
        "unexpected_column",
    ],
)
def test_reject_invalid_report(scenario):
    raw = deepcopy(_report([0.01, 0.80]))
    metrics = raw["metrics"]

    if scenario == "missing_metrics":
        raw["metrics"] = []
    elif scenario == "missing_dataset":
        metrics.pop(0)
    elif scenario == "missing_column":
        metrics.pop()
    elif scenario == "duplicate_column":
        metrics.append(deepcopy(metrics[1]))
    elif scenario == "duplicate_dataset":
        metrics.append(deepcopy(metrics[0]))
    elif scenario == "unsupported_method":
        metrics[1]["config"]["method"] = "unknown"
    elif scenario == "nan_score":
        metrics[1]["value"] = float("nan")
    elif scenario == "infinite_score":
        metrics[1]["value"] = float("inf")
    elif scenario == "invalid_score":
        metrics[1]["value"] = -0.1
    elif scenario == "invalid_threshold":
        metrics[1]["config"]["threshold"] = 0.0
    elif scenario == "invalid_share":
        metrics[0]["value"]["share"] = 1.5
    elif scenario == "inconsistent_count":
        metrics[0]["value"]["count"] = 0
    elif scenario == "inconsistent_share":
        metrics[0]["value"]["share"] = 0.25
    elif scenario == "unexpected_column":
        metrics[1]["config"]["column"] = "unknown"

    with pytest.raises(ValueError):
        _parse_report(raw, ["income", "credit_score"])


def test_missing_optional_dependency(reference):
    with patch(
        "sydrel.adapters.evidently_adapter.is_evidently_available",
        return_value=False,
    ):
        result = run_evidently_drift(
            reference,
            reference.copy(),
        )

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["column_drift"] == {}


@pytest.mark.parametrize(
    "scenario",
    [
        "empty",
        "small_current",
        "small_reference",
        "missing_feature",
        "duplicate_columns",
        "non_finite",
        "insufficient_feature_samples",
        "feature_limit",
        "invalid_limit",
        "no_eligible_features",
    ],
)
def test_invalid_input_returns_unknown(reference, scenario):
    current = reference.copy()
    kwargs = {}

    if scenario == "empty":
        current = current.iloc[:0]
    elif scenario == "small_current":
        current = current.head(5)
    elif scenario == "small_reference":
        reference = reference.head(5)
    elif scenario == "missing_feature":
        current = current.drop(columns=["income"])
    elif scenario == "duplicate_columns":
        current.columns = ["income", "income"]
    elif scenario == "non_finite":
        current.loc[0, "income"] = float("inf")
    elif scenario == "insufficient_feature_samples":
        current.loc[5:, "income"] = float("nan")
    elif scenario == "feature_limit":
        kwargs["max_columns"] = 1
    elif scenario == "invalid_limit":
        kwargs["max_columns"] = 0
    elif scenario == "no_eligible_features":
        reference = reference[["income"]]
        current = current[["income"]]
        kwargs["target_column"] = "income"

    with patch(
        "sydrel.adapters.evidently_adapter.is_evidently_available",
        side_effect=AssertionError("Invalid input reached dependency check"),
    ) as availability:
        result = run_evidently_drift(
            reference,
            current,
            **kwargs,
        )

    availability.assert_not_called()
    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["column_drift"] == {}
    assert "error" in result


@pytest.mark.parametrize("invalid_count", [1, 50, 100])
def test_invalid_numeric_values(reference, invalid_count):
    current = reference.copy()
    current["income"] = current["income"].astype(object)
    current.loc[: invalid_count - 1, "income"] = "invalid"

    with patch(
        "sydrel.adapters.evidently_adapter.is_evidently_available",
    ) as availability:
        result = run_evidently_drift(reference, current)

    availability.assert_not_called()

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["error"] == "Invalid numerical feature values."


def test_wide_dataset_is_not_silently_truncated():
    reference = pd.DataFrame({f"feature_{i}": np.arange(100, dtype=float) for i in range(26)})

    with patch(
        "sydrel.adapters.evidently_adapter.is_evidently_available",
    ) as availability:
        result = run_evidently_drift(
            reference,
            reference.copy(),
        )

    availability.assert_not_called()

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["error"] == "Evidently feature limit exceeded."


@pytest.mark.parametrize(
    ("method", "score", "expected"),
    [
        ("K-S p_value", 0.049999, True),
        ("K-S p_value", 0.05, True),
        ("K-S p_value", 0.050001, False),
        ("Z-test p_value", 0.049999, True),
        ("Z-test p_value", 0.05, False),
        ("Z-test p_value", 0.050001, False),
    ],
)
def test_method_specific_threshold(method, score, expected):
    raw = _report([score, 1.0])

    raw["metrics"][1]["config"]["method"] = method
    raw["metrics"][0]["value"]["count"] = int(expected)
    raw["metrics"][0]["value"]["share"] = int(expected) / 2

    result = _parse_report(
        raw,
        ["income", "credit_score"],
    )

    assert result["available"] is True
    assert result["column_drift"]["income"]["drift_detected"] is expected
    assert result["dataset_drift"] == int(expected) / 2


def test_shared_input_normalization():
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame(
        {
            "income": list(range(100)),
            "active": [True, False] * 50,
            "category": ["A", "B"] * 50,
            "target": [0, 1] * 50,
        }
    )

    current = reference.copy()
    current["income"] = current["income"].astype(str)

    prepared = prepare_drift_inputs(
        reference,
        current,
        target_column="target",
    )

    assert prepared.features == ("income", "active", "category")
    assert prepared.numerical == ("income",)
    assert prepared.categorical == ("active", "category")

    pd.testing.assert_frame_equal(
        prepared.reference,
        prepared.current,
    )


def test_shared_input_does_not_mutate_callers():
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"income": list(range(100))})
    current = reference.astype(str)

    original_reference = reference.copy(deep=True)
    original_current = current.copy(deep=True)

    prepare_drift_inputs(reference, current)

    pd.testing.assert_frame_equal(reference, original_reference)
    pd.testing.assert_frame_equal(current, original_current)


def test_shared_input_preserves_nulls():
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame(
        {
            "income": [None] + list(range(1, 100)),
            "category": [None] + ["A"] * 99,
        }
    )

    prepared = prepare_drift_inputs(reference, reference.copy())

    assert pd.isna(prepared.reference.loc[0, "income"])
    assert pd.isna(prepared.current.loc[0, "category"])
    assert prepared.current["income"].count() == 99
    assert prepared.current["category"].count() == 99


@pytest.mark.parametrize(
    "invalid_value",
    [True, False, "invalid", float("inf"), float("-inf"), 1 + 2j],
)
def test_shared_input_rejects_invalid_numerical_values(invalid_value):
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"income": list(range(100))})

    current = pd.DataFrame(
        {
            "income": pd.Series(
                [invalid_value] + list(range(1, 100)),
                dtype=object,
            )
        }
    )

    with pytest.raises(ValueError):
        prepare_drift_inputs(reference, current)


@pytest.mark.parametrize("limit", [True, False, 0, -1, 1.5, "25"])
def test_shared_input_rejects_invalid_feature_limits(limit):
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"income": list(range(100))})

    with pytest.raises(ValueError, match="Invalid feature limit"):
        prepare_drift_inputs(
            reference,
            reference.copy(),
            max_columns=limit,
        )


def test_shared_input_supports_wide_native_datasets():
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({f"feature_{index}": list(range(100)) for index in range(26)})

    prepared = prepare_drift_inputs(reference, reference.copy())

    assert len(prepared.features) == 26

    with pytest.raises(ValueError, match="feature limit exceeded"):
        prepare_drift_inputs(
            reference,
            reference.copy(),
            max_columns=25,
        )


def test_shared_input_rejects_insufficient_non_null_samples():
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"income": list(range(100))})

    current = pd.DataFrame({"income": [None] * 71 + list(range(29))})

    with pytest.raises(ValueError, match="Insufficient valid feature samples"):
        prepare_drift_inputs(reference, current)


@pytest.mark.parametrize(
    "value",
    [
        2**53,
        2**53 + 1,
        -(2**53),
        -(2**53 + 1),
        str(2**53 + 1),
        str(-(2**53 + 1)),
        "9.007199254740993e15",
        "9007199254740991.5",
    ],
)
def test_reject_unsafe_numeric_precision(value):
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"value": list(range(100))})

    current = pd.DataFrame({"value": pd.Series([value] * 100, dtype=object)})

    with pytest.raises(
        ValueError,
        match="Unsafe numerical precision",
    ):
        prepare_drift_inputs(reference, current)


@pytest.mark.parametrize(
    "value",
    [
        2**53 - 1,
        -(2**53 - 1),
        str(2**53 - 1),
        str(-(2**53 - 1)),
    ],
)
def test_accept_safe_numeric_boundary(value):
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"value": list(range(100))})

    current = pd.DataFrame({"value": pd.Series([value] * 100, dtype=object)})

    prepared = prepare_drift_inputs(reference, current)

    assert int(prepared.current.iloc[0, 0]) == int(value)


@pytest.mark.parametrize(
    "reference_values,current_values",
    [
        (["1", "2"], [1, 2]),
        ([True, False], ["True", "False"]),
        (["True", "False"], [True, False]),
        (["A", "B"], ["A", 1]),
        (["A", 1], ["A", 1]),
        (["A", "B"], [b"A", b"B"]),
    ],
)
def test_reject_incompatible_categorical_types(
    reference_values,
    current_values,
):
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame(
        {
            "category": pd.Series(
                reference_values * 50,
                dtype=object,
            )
        }
    )

    current = pd.DataFrame(
        {
            "category": pd.Series(
                current_values * 50,
                dtype=object,
            )
        }
    )

    with pytest.raises(
        ValueError,
        match="Incompatible categorical feature types",
    ):
        prepare_drift_inputs(reference, current)


@pytest.mark.parametrize(
    "values",
    [
        ["A", "B", None],
        [True, False, None],
    ],
)
def test_accept_compatible_nullable_categories(values):
    from sydrel.adapters._drift_inputs import prepare_drift_inputs

    reference = pd.DataFrame({"category": pd.Series(values * 50, dtype=object)})

    prepared = prepare_drift_inputs(
        reference,
        reference.copy(),
    )

    assert prepared.categorical == ("category",)
    assert prepared.current["category"].isna().sum() == 50

    pd.testing.assert_frame_equal(
        prepared.reference,
        prepared.current,
    )


def test_adapter_unsafe_precision_returns_unknown():
    from sydrel.adapters.evidently_adapter import run_evidently_drift

    reference = pd.DataFrame({"value": list(range(100))})

    current = pd.DataFrame({"value": [2**53 + 1] * 100})

    result = run_evidently_drift(reference, current)

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["column_drift"] == {}
    assert result["error"] == "Unsafe numerical precision."


def test_adapter_categorical_mismatch_returns_unknown():
    from sydrel.adapters.evidently_adapter import run_evidently_drift

    reference = pd.DataFrame({"category": ["1", "2"] * 50})

    current = pd.DataFrame({"category": [1, 2] * 50})

    result = run_evidently_drift(reference, current)

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["column_drift"] == {}
    assert result["error"] == ("Incompatible categorical feature types.")


@pytest.mark.parametrize(
    ("scenario", "expected_drifted"),
    [
        ("identical", set()),
        ("numeric_strings", set()),
        ("numeric_drift", {"income", "credit_score"}),
        ("categorical_drift", {"active", "category"}),
        ("nullable", set()),
        ("target_changed", set()),
    ],
)
def test_real_evidently_runtime(scenario, expected_drifted):
    """Verify the actual optional integration without mocked reports."""
    import os
    from importlib.metadata import version

    import numpy as np
    import pandas as pd

    from sydrel.adapters.evidently_adapter import (
        is_evidently_available,
        run_evidently_drift,
    )

    if os.environ.get("SYDREL_REQUIRE_EVIDENTLY") != "1":
        pytest.skip("Dedicated Evidently runtime verification is not enabled.")

    assert version("evidently") == "0.7.23"
    assert version("pandas") == "2.3.3"
    assert is_evidently_available(), "Required Evidently integration unavailable."

    rng = np.random.default_rng(42)

    reference = pd.DataFrame(
        {
            "income": rng.normal(50000, 10000, 500),
            "credit_score": rng.normal(700, 50, 500),
            "active": [True, False] * 250,
            "category": ["A", "B"] * 250,
            "target": [0, 1] * 250,
        }
    )

    current = reference.copy(deep=True)

    if scenario == "numeric_strings":
        current["income"] = current["income"].astype(str)
    elif scenario == "numeric_drift":
        current["income"] += 35000
        current["credit_score"] -= 150
    elif scenario == "categorical_drift":
        current["active"] = [True] * 450 + [False] * 50
        current["category"] = ["A"] * 450 + ["B"] * 50
    elif scenario == "nullable":
        for frame in (reference, current):
            frame.loc[:9, "income"] = np.nan
            frame.loc[:9, "category"] = None
    elif scenario == "target_changed":
        current["target"] = 1 - current["target"]

    reference_before = reference.copy(deep=True)
    current_before = current.copy(deep=True)

    result = run_evidently_drift(
        reference,
        current,
        target_column="target",
    )

    expected_features = {
        "income",
        "credit_score",
        "active",
        "category",
    }

    assert result["available"] is True, result
    assert result["engine"] == "evidently"
    assert set(result["column_drift"]) == expected_features

    observed_drifted = {
        name for name, details in result["column_drift"].items() if details["drift_detected"]
    }

    assert observed_drifted == expected_drifted
    assert result["dataset_drift"] == pytest.approx(len(expected_drifted) / len(expected_features))
    assert result["drift_detected"] is (len(expected_drifted) >= 2)

    pd.testing.assert_frame_equal(reference, reference_before)
    pd.testing.assert_frame_equal(current, current_before)


def test_real_evidently_runtime_invalid_input():
    """Invalid data must remain unknown even with Evidently installed."""
    import os

    import pandas as pd

    from sydrel.adapters.evidently_adapter import (
        is_evidently_available,
        run_evidently_drift,
    )

    if os.environ.get("SYDREL_REQUIRE_EVIDENTLY") != "1":
        pytest.skip("Dedicated Evidently runtime verification is not enabled.")

    assert is_evidently_available()

    reference = pd.DataFrame({"income": range(100)})
    current = reference.copy()
    current["income"] = current["income"].astype(object)
    current.loc[0, "income"] = "invalid"

    result = run_evidently_drift(reference, current)

    assert result["available"] is False
    assert result["drift_detected"] is None
    assert result["dataset_drift"] is None
    assert result["column_drift"] == {}
