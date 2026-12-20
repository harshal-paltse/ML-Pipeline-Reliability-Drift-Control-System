#!/usr/bin/env python3
"""
Model Health Monitoring Script — delegates performance evaluation and alerts to Sydrel core.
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
from sydrel.performance import evaluate_performance  # noqa: E402

logger = logging.getLogger("sydrel.scripts.health")


def main() -> int:
    log_dir = _ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[logging.FileHandler(log_dir / "model_health_monitor.log"), logging.StreamHandler()],
    )

    cur_path = os.getenv("INFERENCE_DATA_PATH", "data/inference/current.parquet")
    dispatcher = AlertDispatcher()

    try:
        df = load_dataframe(cur_path)
        y_pred = df["prediction"].tolist() if "prediction" in df.columns else None
        y_true = df["target"].tolist() if "target" in df.columns else None
        confs = df["confidence"].tolist() if "confidence" in df.columns else None

        report = evaluate_performance(y_pred=y_pred, y_true=y_true, confidences=confs)
        low_ratio = report.confidence_metrics.get("low_confidence_ratio", 0.0)
        if low_ratio > 0.3:
            dispatcher.dispatch(
                alert_type="confidence_decay",
                severity="medium",
                message=f"High ratio of low confidence predictions: {low_ratio:.1%}",
                details=report.model_dump(mode="json"),
            )
        logger.info("Model health check completed: %s", json.dumps(report.model_dump(mode="json"), indent=2))
        return 0
    except Exception as exc:
        logger.error("Error during model health monitoring: %s", exc)
        dispatcher.dispatch(
            alert_type="monitoring_failure",
            severity="critical",
            message="Model health monitoring script failed.",
            details={"error": str(exc), "component": "model_health_monitor"},
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
