"""Legacy monitoring bridge for optional and native drift evaluation."""

from __future__ import annotations

import logging
import math
import sys
from pathlib import Path
from typing import Any

import pandas as pd

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sydrel.adapters._drift_inputs import (  # noqa: E402
    MIN_SAMPLES,
    prepare_drift_inputs,
)
from sydrel.adapters.evidently_adapter import run_evidently_drift  # noqa: E402
from sydrel.adapters.io import load_dataframe  # noqa: E402
from sydrel.drift import detect_drift  # noqa: E402

logger = logging.getLogger(__name__)

_TARGET_COLUMN = "target"
_EVIDENTLY_MAX_COLUMNS = 25


def _unknown(
    reason: str,
    *,
    engine: str | None = None,
) -> dict[str, Any]:
    """Return an explicit incomplete or unsuccessful evaluation."""
    return {
        "available": False,
        "engine": engine,
        "dataset_drift": None,
        "drift_detected": None,
        "column_drift": {},
        "error": reason,
    }


def _run_native(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    features: list[str],
) -> dict[str, Any]:
    """Evaluate all eligible features with the native Sydrel engine."""
    report = detect_drift(
        current.loc[:, features],
        reference.loc[:, features],
        features=features,
    )

    results = report.features

    if (
        len(results) != len(features)
        or {item.feature for item in results} != set(features)
        or report.warnings
    ):
        return _unknown(
            "Native drift evaluation was incomplete.",
            engine="sydrel",
        )

    column_drift: dict[str, Any] = {}

    for item in results:
        if item.details.get("skipped_reason") is not None or item.sample_count < MIN_SAMPLES:
            return _unknown(
                "Native drift evaluation skipped a feature.",
                engine="sydrel",
            )

        if not all(
            math.isfinite(value)
            for value in (
                item.statistic,
                item.p_value,
                item.psi,
                item.effect_size,
            )
        ):
            return _unknown(
                "Native drift evaluation produced invalid metrics.",
                engine="sydrel",
            )

        column_drift[item.feature] = {
            "drift_detected": item.is_drifted,
            "drift_score": item.statistic,
            "method": item.method,
            "score_type": "test_statistic",
            "p_value": item.p_value,
            "psi": item.psi,
        }

    drifted_count = sum(item["drift_detected"] for item in column_drift.values())

    return {
        "available": True,
        "engine": "sydrel",
        "dataset_drift": drifted_count / len(features),
        "drift_detected": drifted_count > 0,
        "column_drift": column_drift,
        "decision_rule": "any_feature",
    }


def detect_data_drift(
    reference_path: str = "data/training/reference.parquet",
    current_path: str = "data/inference/current.parquet",
) -> dict[str, Any]:
    """Evaluate drift with explicit native fallback and failure results."""
    try:
        reference = load_dataframe(reference_path)
        current = load_dataframe(current_path)
    except Exception as exc:
        logger.warning(
            "Drift dataset loading failed (%s).",
            type(exc).__name__,
        )
        return _unknown("Unable to load drift datasets.")

    try:
        prepared = prepare_drift_inputs(
            reference,
            current,
            target_column=_TARGET_COLUMN,
        )
        features = list(prepared.features)
    except ValueError as exc:
        return _unknown(str(exc))
    except Exception as exc:
        logger.warning(
            "Drift input validation failed (%s).",
            type(exc).__name__,
        )
        return _unknown("Unable to validate drift datasets.")

    fallback_reason = "Evidently feature limit exceeded."

    if len(features) <= _EVIDENTLY_MAX_COLUMNS:
        try:
            result = run_evidently_drift(
                reference,
                current,
                target_column=_TARGET_COLUMN,
                max_columns=_EVIDENTLY_MAX_COLUMNS,
            )

            if (
                result.get("available") is True
                and isinstance(result.get("drift_detected"), bool)
                and set(result.get("column_drift", {})) == set(features)
            ):
                return {
                    **result,
                    "decision_rule": "drift_share_threshold",
                }

            fallback_reason = result.get(
                "error",
                "Evidently evaluation was incomplete.",
            )

        except Exception as exc:
            logger.warning(
                "Optional drift engine failed (%s).",
                type(exc).__name__,
            )
            fallback_reason = "Evidently evaluation failed."

    try:
        result = _run_native(
            prepared.reference,
            prepared.current,
            features,
        )
        result["fallback_reason"] = fallback_reason
        return result

    except Exception as exc:
        logger.warning(
            "Native drift evaluation failed (%s).",
            type(exc).__name__,
        )

        result = _unknown(
            "Native drift evaluation could not be completed.",
            engine="sydrel",
        )
        result["fallback_reason"] = fallback_reason
        return result
