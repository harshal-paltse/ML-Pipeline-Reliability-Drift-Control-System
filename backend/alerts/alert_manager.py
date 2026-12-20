"""
AlertManager — adapter delegating notification delivery to `sydrel.adapters.alerts.AlertDispatcher`
and enforcing `sydrel.remediation.RemediationExecutor` authorization governance.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sydrel.adapters.alerts import AlertDispatcher  # noqa: E402
from sydrel.remediation import (  # noqa: E402
    ExecutionEnvironment,
    RemediationActionType,
    RemediationApproval,
    RemediationExecutor,
    RemediationPlan,
)

logger = logging.getLogger(__name__)


class AlertManager:
    """Dispatches alerts safely via AlertDispatcher and gates remediations via RemediationExecutor."""

    def __init__(self) -> None:
        self._dispatcher = AlertDispatcher()
        self._remediation = RemediationExecutor()

    def send_email_alert(self, subject: str, message: str, recipients: List[str]) -> bool:
        if not recipients:
            return False
        self._dispatcher.recipients = recipients
        return self._dispatcher.send_email(subject, message)

    def send_slack_alert(self, message: str, channel: str = "#ml-alerts") -> bool:
        if not self._dispatcher.slack_webhook_url:
            return False
        return self._dispatcher.send_webhook(
            self._dispatcher.slack_webhook_url,
            {"channel": channel, "text": message, "username": "Sydrel"},
        )

    def trigger_rollback(
        self,
        model_id: int,
        *,
        model_name: str = "default",
        model_version: str = "v1",
        approval: RemediationApproval | None = None,
    ) -> bool:
        """Production rollback requires explicit verifiable human authorization (never auto-runs)."""
        plan = RemediationPlan(
            model_name=model_name,
            model_version=model_version,
            environment=ExecutionEnvironment.PRODUCTION,
            affects_live_traffic=True,
            incident_summary=f"Rollback requested for model_id={model_id}",
            recommended_action=RemediationActionType.ROLLBACK_MODEL,
        )
        res = self._remediation.execute(plan, dry_run=False, approval=approval)
        logger.warning("Rollback request for model_id=%s -> status=%s", model_id, res.status)
        return res.status == "verified"

    def trigger_retraining(
        self,
        model_name: str,
        *,
        model_version: str = "v1",
        approval: RemediationApproval | None = None,
    ) -> bool:
        """Production retraining requires explicit verifiable human authorization (never auto-runs)."""
        plan = RemediationPlan(
            model_name=model_name,
            model_version=model_version,
            environment=ExecutionEnvironment.PRODUCTION,
            affects_live_traffic=True,
            incident_summary=f"Retraining requested for model={model_name}",
            recommended_action=RemediationActionType.TRIGGER_RETRAINING,
        )
        res = self._remediation.execute(plan, dry_run=False, approval=approval)
        logger.warning("Retraining request for model=%s -> status=%s", model_name, res.status)
        return res.status == "verified"

    def handle_alert(self, alert_type: str, severity: str, details: Dict[str, Any]) -> None:
        """Dispatch notifications with deduplication; never auto-mutate production models."""
        self._dispatcher.dispatch(
            alert_type=alert_type,
            severity=severity,
            message=f"{alert_type} ({severity})",
            details=details,
        )


alert_manager = AlertManager()
