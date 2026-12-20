"""
Health Monitor Service — thin adapter delegating health evaluation to `sydrel.health`.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict

import pandas as pd
from sqlalchemy.orm import Session

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database.models import Alert, InferenceLog, Model  # noqa: E402
from sydrel.core.types import HealthStatus  # noqa: E402
from sydrel.drift import DriftConfig  # noqa: E402
from sydrel.health import evaluate_health  # noqa: E402


class HealthMonitor:
    def __init__(self) -> None:
        self.health_thresholds = {
            "good": {"drift_score": 0.2, "confidence_threshold": 0.7, "low_confidence_ratio": 0.1},
            "warning": {"drift_score": 0.4, "confidence_threshold": 0.6, "low_confidence_ratio": 0.2},
            "critical": {"drift_score": 0.6, "confidence_threshold": 0.5, "low_confidence_ratio": 0.3},
        }

    def calculate_health_score(self, model_id: int, db: Session) -> Dict:
        """Evaluate model health via `sydrel.health.evaluate_health`."""
        model = db.query(Model).filter(Model.id == model_id).first()
        if not model:
            return {"status": "critical", "score": 0, "message": "Model not found"}

        recent_logs = (
            db.query(InferenceLog)
            .filter(
                InferenceLog.model_id == model_id,
                InferenceLog.timestamp >= datetime.now(timezone.utc) - timedelta(hours=24),
            )
            .order_by(InferenceLog.timestamp.desc())
            .limit(1000)
            .all()
        )
        if not recent_logs:
            return {"status": "warning", "score": 50, "message": "No recent predictions to analyze"}

        # Compare recent window against earlier window when available
        ordered = list(reversed(recent_logs))
        split_idx = max(1, len(ordered) // 2)
        ref_df = pd.DataFrame([log.input_data or {} for log in ordered[:split_idx]])
        cur_df = pd.DataFrame([log.input_data or {} for log in ordered[split_idx:]])
        if cur_df.empty:
            cur_df = ref_df.copy()

        confs = [float(log.confidence) for log in recent_logs if log.confidence is not None]
        report = evaluate_health(
            cur_df,
            ref_df,
            confidences=confs or None,
            drift_config=DriftConfig(min_samples=10),
        )

        issues = [i.message for i in report.quality.issues]
        if report.drift.drifted_features:
            issues.append(f"Data drift detected on: {', '.join(report.drift.drifted_features)}")
        avg_conf = report.performance.confidence_metrics.get("avg_confidence", 1.0)
        low_conf = report.performance.confidence_metrics.get("low_confidence_ratio", 0.0)
        if avg_conf < self.health_thresholds["warning"]["confidence_threshold"]:
            issues.append(f"Low average confidence: {avg_conf:.2f}")

        status_map = {
            HealthStatus.HEALTHY: "good",
            HealthStatus.DEGRADED: "warning",
            HealthStatus.CRITICAL: "critical",
        }
        return {
            "status": status_map[report.status],
            "score": report.health_score,
            "metrics": {
                "avg_confidence": avg_conf,
                "low_confidence_ratio": low_conf,
                "drift_score": report.drift.drift_score,
                "failure_score": report.quality.failure_score,
            },
            "issues": issues,
            "timestamp": report.timestamp.isoformat(),
        }

    def check_and_alert(self, model_id: int, db: Session) -> list:
        """Evaluate health and persist deduplicated alerts."""
        health = self.calculate_health_score(model_id, db)
        alerts_created = []

        if health["status"] in ("critical", "warning"):
            sev = "critical" if health["status"] == "critical" else "high"
            existing = db.query(Alert).filter(
                Alert.type == "health", Alert.status == "active", Alert.severity == sev
            ).first()
            if not existing:
                db.add(
                    Alert(
                        type="health",
                        severity=sev,
                        message=f"Model health is {health['status'].upper()} (Score: {health['score']})",
                        details=health,
                    )
                )
                alerts_created.append(f"{health['status']}_health")

        metrics = health.get("metrics", {})
        if metrics.get("drift_score", 0) > self.health_thresholds["warning"]["drift_score"]:
            existing = db.query(Alert).filter(Alert.type == "drift", Alert.status == "active").first()
            if not existing:
                db.add(
                    Alert(
                        type="drift",
                        severity="high",
                        message=f"Data drift detected (Score: {metrics['drift_score']:.2f})",
                        details=metrics,
                    )
                )
                alerts_created.append("drift")

        db.commit()
        return alerts_created


health_monitor = HealthMonitor()
