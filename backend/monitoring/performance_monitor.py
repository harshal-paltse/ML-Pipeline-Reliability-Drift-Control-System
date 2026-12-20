"""
Performance Monitor — thin adapter delegating metric computation to `sydrel.performance`.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Dict, Literal

from sqlalchemy.orm import Session

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database.models import InferenceLog  # noqa: E402
from sydrel.core.types import TaskType  # noqa: E402
from sydrel.performance import evaluate_performance  # noqa: E402

logger = logging.getLogger(__name__)

TaskTypeLiteral = Literal["classification", "regression"]


def monitor_model_performance(
    model_id: int,
    db: Session,
    task_type: TaskTypeLiteral = "classification",
    lookback_limit: int = 1000,
) -> Dict:
    """
    Compute performance and confidence metrics for a model via `sydrel.performance.evaluate_performance`.
    """
    try:
        logs = (
            db.query(InferenceLog)
            .filter(InferenceLog.model_id == model_id)
            .order_by(InferenceLog.timestamp.desc())
            .limit(lookback_limit)
            .all()
        )

        if not logs:
            logger.warning("No inference logs found for model_id=%d.", model_id)
            return {"error": "No inference logs found for this model."}

        predictions_all, actuals_all, confidences = [], [], []
        for log in logs:
            pred = log.prediction.get("prediction") if isinstance(log.prediction, dict) else log.prediction
            actual = log.prediction.get("actual") if isinstance(log.prediction, dict) else None
            if pred is not None:
                predictions_all.append(pred)
                actuals_all.append(actual)
            if log.confidence is not None:
                confidences.append(log.confidence)

        report = evaluate_performance(
            y_pred=predictions_all or None,
            y_true=actuals_all if predictions_all else None,
            confidences=confidences or None,
            task_type=TaskType(task_type),
        )

        metrics: Dict = {
            **report.metrics,
            "labeled_sample_size": report.labeled_count,
            "total_predictions": len(logs),
            **report.confidence_metrics,
        }
        logger.info("Performance metrics computed for model_id=%d (%d logs).", model_id, len(logs))
        return metrics
    except Exception:
        logger.exception("Failed to compute performance metrics for model_id=%d.", model_id)
        return {"error": "Failed to compute performance metrics. See server logs."}
