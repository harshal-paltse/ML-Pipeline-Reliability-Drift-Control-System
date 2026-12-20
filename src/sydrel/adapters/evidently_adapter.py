"""Optional Evidently AI adapter (only loaded when `sydrel[evidently]` is installed)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def is_evidently_available() -> bool:
    try:
        import evidently  # noqa: F401

        return True
    except ImportError:
        return False


def run_evidently_drift(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    *,
    target_column: str | None = None,
    max_columns: int = 25,
) -> dict[str, Any]:
    """Optional wrapper around Evidently DatasetDriftMetric & ColumnDriftMetric."""
    if not is_evidently_available():
        return {"available": False, "drift_detected": False, "dataset_drift": 0.0}

    from evidently import ColumnMapping
    from evidently.metrics import ColumnDriftMetric, DatasetDriftMetric
    from evidently.report import Report

    mapping = ColumnMapping()
    mapping.target = target_column
    mapping.prediction = None
    mapping.numerical_features = reference.select_dtypes(include=[np.number]).columns.tolist()
    mapping.categorical_features = reference.select_dtypes(exclude=[np.number]).columns.tolist()

    cols = (mapping.numerical_features + mapping.categorical_features)[:max_columns]
    metrics_list = [DatasetDriftMetric()] + [ColumnDriftMetric(column_name=c) for c in cols]

    report = Report(metrics=metrics_list)
    report.run(reference_data=reference, current_data=current, column_mapping=mapping)
    raw = report.as_dict()

    ds_res = raw["metrics"][0]["result"]
    col_drift: dict[str, Any] = {}
    for m in raw["metrics"][1:]:
        cname = m["metric_args"]["column_name"]
        col_drift[cname] = {
            "drift_detected": bool(m["result"]["drift_detected"]),
            "drift_score": float(m["result"]["drift_score"]),
        }

    return {
        "available": True,
        "dataset_drift": float(ds_res["drift_share"]),
        "drift_detected": bool(ds_res["dataset_drift"]),
        "column_drift": col_drift,
    }
