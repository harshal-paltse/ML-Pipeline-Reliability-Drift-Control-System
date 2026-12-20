#!/usr/bin/env python3
"""
Data Drift Monitoring Script — delegates drift detection and alert dispatch to Sydrel core.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SRC = _ROOT / "src"
for p in (str(_SRC), str(_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from sydrel.adapters.alerts import AlertDispatcher  # noqa: E402
from sydrel.adapters.io import load_dataframe  # noqa: E402
from sydrel.drift import detect_drift  # noqa: E402

logger = logging.getLogger("sydrel.scripts.drift")


def main() -> int:
    log_dir = _ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[logging.FileHandler(log_dir / "drift_monitor.log"), logging.StreamHandler()],
    )

    ref_path = os.getenv("REFERENCE_DATA_PATH", "data/training/reference.parquet")
    cur_path = os.getenv("INFERENCE_DATA_PATH", "data/inference/current.parquet")
    dispatcher = AlertDispatcher()

    try:
        ref_df = load_dataframe(ref_path)
        cur_df = load_dataframe(cur_path)
        report = detect_drift(cur_df, ref_df)
        if report.drifted_features:
            logger.warning("Data drift detected on features: %s", report.drifted_features)
            dispatcher.dispatch(
                alert_type="drift",
                severity="high",
                message=f"Data drift detected on {len(report.drifted_features)} feature(s).",
                details=report.model_dump(mode="json"),
            )
        else:
            logger.info("No data drift detected.")
        logger.info("Drift check completed: %s", json.dumps(report.model_dump(mode="json"), indent=2))
        return 0
    except Exception as exc:
        logger.error("Error during drift monitoring: %s", exc)
        dispatcher.dispatch(
            alert_type="monitoring_failure",
            severity="critical",
            message="Drift monitoring script failed.",
            details={"error": str(exc), "component": "drift_monitor"},
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
