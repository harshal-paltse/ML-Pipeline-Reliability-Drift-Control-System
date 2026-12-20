"""
Drift Detector — thin adapter delegating to `sydrel.adapters.evidently_adapter` and `sydrel.drift`.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sydrel.adapters.evidently_adapter import is_evidently_available, run_evidently_drift  # noqa: E402
from sydrel.adapters.io import load_dataframe  # noqa: E402
from sydrel.drift import detect_drift  # noqa: E402

logger = logging.getLogger(__name__)
EVIDENTLY_AVAILABLE = is_evidently_available()


def detect_data_drift(
    reference_path: str = "data/training/reference.parquet",
    current_path: str = "data/inference/current.parquet",
):
    """Detect data drift using Evidently adapter when enabled, or core Sydrel drift engine."""
    if not EVIDENTLY_AVAILABLE:
        return {"drift_detected": False, "dataset_drift": 0.0, "message": "Evidently AI not installed"}

    try:
        reference_data = load_dataframe(reference_path)
        current_data = load_dataframe(current_path)
        ev_res = run_evidently_drift(reference_data, current_data, target_column="target")
        if ev_res.get("available"):
            return {
                "dataset_drift": ev_res["dataset_drift"],
                "drift_detected": ev_res["drift_detected"],
                "column_drift": ev_res["column_drift"],
            }
        core_report = detect_drift(current_data, reference_data)
        return {
            "dataset_drift": core_report.drift_score,
            "drift_detected": bool(core_report.drifted_features),
            "column_drift": {
                f.feature: {"drift_detected": f.is_drifted, "drift_score": f.statistic}
                for f in core_report.features
            },
        }
    except Exception as exc:
        logger.warning("Drift check failed: %s", exc)
        return {"error": str(exc), "drift_detected": False}
