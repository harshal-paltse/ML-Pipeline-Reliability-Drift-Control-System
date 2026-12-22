"""Optional Evidently integration for tabular feature drift."""

from __future__ import annotations

import logging
import math
from typing import Any

import pandas as pd

from sydrel.adapters._drift_inputs import prepare_drift_inputs

logger = logging.getLogger(__name__)

_DATASET_METRIC = "evidently:metric_v2:DriftedColumnsCount"
_COLUMN_METRIC = "evidently:metric_v2:ValueDrift"
_P_VALUE_METHODS = {"K-S p_value", "Z-test p_value"}


def is_evidently_available() -> bool:
    """Check whether the modern Evidently API can be imported."""
    try:
        from evidently import DataDefinition, Dataset, Report  # noqa: F401
        from evidently.presets import DataDriftPreset  # noqa: F401
    except Exception as exc:
        logger.debug(
            "Evidently unavailable (%s).",
            type(exc).__name__,
        )
        return False

    return True


def _unavailable(reason: str) -> dict[str, Any]:
    """Return an explicit unsuccessful evaluation."""
    return {
        "available": False,
        "engine": "evidently",
        "drift_detected": None,
        "dataset_drift": None,
        "column_drift": {},
        "error": reason,
    }


def _parse_report(
    raw: dict[str, Any],
    columns: list[str],
) -> dict[str, Any]:
    """Normalize and validate modern Evidently report metrics."""
    metrics = raw.get("metrics")

    if not columns or not isinstance(metrics, list) or not metrics:
        raise ValueError("Missing drift metrics or features.")

    share: float | None = None
    count: float | None = None
    threshold: float | None = None
    column_drift: dict[str, Any] = {}

    for metric in metrics:
        config = metric["config"]
        metric_type = config.get("type")

        if metric_type == _DATASET_METRIC:
            if share is not None:
                raise ValueError("Duplicate dataset drift metric.")

            share = float(metric["value"]["share"])
            count = float(metric["value"]["count"])
            threshold = float(config["drift_share"])

            if not all(math.isfinite(v) for v in (share, count, threshold)):
                raise ValueError("Non-finite dataset metric.")

            if not 0.0 <= share <= 1.0:
                raise ValueError("Invalid dataset drift share.")

            if not 0.0 < threshold <= 1.0:
                raise ValueError("Invalid dataset threshold.")

            if not 0.0 <= count <= len(columns):
                raise ValueError("Invalid drifted feature count.")

            if not count.is_integer():
                raise ValueError("Non-integer drifted feature count.")

        elif metric_type == _COLUMN_METRIC:
            column = config["column"]
            method = config["method"]
            limit = float(config["threshold"])
            score = float(metric["value"])

            if column not in columns or column in column_drift:
                raise ValueError("Unexpected or duplicate feature metric.")

            if method not in _P_VALUE_METHODS:
                raise ValueError("Unsupported statistical drift method.")

            if not math.isfinite(score) or not math.isfinite(limit):
                raise ValueError("Non-finite feature metric.")

            if not 0.0 <= score <= 1.0:
                raise ValueError("Invalid feature p-value.")

            if not 0.0 < limit <= 1.0:
                raise ValueError("Invalid feature threshold.")

            column_drift[column] = {
                "drift_detected": (score <= limit if method == "K-S p_value" else score < limit),
                "drift_score": score,
                "method": method,
                "threshold": limit,
                "score_type": "p_value",
            }

    if share is None or count is None or threshold is None:
        raise ValueError("Missing dataset drift metric.")

    if set(column_drift) != set(columns):
        raise ValueError("Incomplete feature drift report.")

    observed_count = sum(item["drift_detected"] for item in column_drift.values())

    if observed_count != count:
        raise ValueError("Inconsistent drifted feature count.")

    if not math.isclose(
        share,
        observed_count / len(columns),
        rel_tol=1e-9,
        abs_tol=1e-9,
    ):
        raise ValueError("Inconsistent dataset drift share.")

    return {
        "available": True,
        "engine": "evidently",
        "dataset_drift": share,
        "drift_detected": share >= threshold,
        "column_drift": column_drift,
        "dataset_threshold": threshold,
    }


def run_evidently_drift(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    *,
    target_column: str | None = None,
    max_columns: int = 25,
) -> dict[str, Any]:
    """Evaluate validated feature data using optional Evidently."""

    try:
        if type(max_columns) is not int or max_columns < 1:
            raise ValueError("Invalid feature limit.")

        prepared = prepare_drift_inputs(
            reference,
            current,
            target_column=target_column,
            max_columns=max_columns,
        )

    except ValueError as exc:
        return _unavailable(str(exc))

    except Exception as exc:
        logger.warning(
            "Drift input preparation failed: %s",
            type(exc).__name__,
        )
        return _unavailable("Drift input preparation failed.")

    if not is_evidently_available():
        return _unavailable("Evidently is unavailable.")

    try:
        from evidently import DataDefinition, Dataset, Report
        from evidently.presets import DataDriftPreset

        definition = DataDefinition(
            numerical_columns=list(prepared.numerical),
            categorical_columns=list(prepared.categorical),
        )

        reference_dataset = Dataset.from_pandas(
            prepared.reference,
            data_definition=definition,
        )

        current_dataset = Dataset.from_pandas(
            prepared.current,
            data_definition=definition,
        )

        report = Report(
            [
                DataDriftPreset(drift_share=0.5),
            ]
        )

        result = report.run(
            current_dataset,
            reference_dataset,
        )

        return _parse_report(
            result.dict(),
            list(prepared.features),
        )

    except Exception as exc:
        logger.warning(
            "Evidently evaluation failed: %s",
            type(exc).__name__,
        )
        return _unavailable("Evidently evaluation failed.")
