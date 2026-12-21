"""Typed models for safe, verified, and human-authorized remediation workflows."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sydrel.core.types import utc_now

_AUTOMATED_APPROVER_NAMES = {"auto", "automated", "system", "bot", "ai", "agent", "sydrel", "ci"}


class ExecutionEnvironment(str, Enum):
    """Execution target environment for remediation actions."""

    SANDBOX = "sandbox"
    CANARY = "canary"
    PRODUCTION = "production"


class RemediationActionType(str, Enum):
    QUARANTINE_BATCH = "quarantine_batch"
    FALLBACK_BASELINE = "fallback_baseline"
    ROLLBACK_MODEL = "rollback_model"
    TRIGGER_RETRAINING = "trigger_retraining"
    DEPLOY_MODEL = "deploy_model"
    RECALIBRATE_PROBABILITIES = "recalibrate_probabilities"
    NOTIFY_ONLY = "notify_only"


class VerificationCheck(BaseModel):
    """Single pre-flight or post-remediation verification assertion."""

    name: str
    passed: bool
    measured_value: float | str | bool | None = None
    detail: str


class RemediationApproval(BaseModel):
    """Verifiable human authorization record bound to a specific action, environment, and model."""

    model_config = ConfigDict(protected_namespaces=())

    approval_id: str = Field(..., min_length=1)
    approver: str = Field(..., min_length=1)
    approved_action: RemediationActionType
    environment: ExecutionEnvironment
    model_name: str = Field(..., min_length=1)
    model_version: str = Field(..., min_length=1)
    approved_at: datetime
    expires_at: datetime
    signature: str | None = None

    @model_validator(mode="after")
    def _validate_fields(self) -> RemediationApproval:
        if not self.approval_id.strip():
            raise ValueError("approval_id must not be blank.")
        approver_clean = self.approver.strip()
        if not approver_clean:
            raise ValueError("approver must not be blank.")
        if approver_clean.lower() in _AUTOMATED_APPROVER_NAMES:
            raise ValueError(f"approver '{self.approver}' must identify a human authorizer.")
        if not self.model_name.strip() or not self.model_version.strip():
            raise ValueError("model_name and model_version must not be blank.")
        if self.approved_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("approved_at and expires_at must be timezone-aware datetimes.")
        if self.expires_at <= self.approved_at:
            raise ValueError("expires_at must be strictly later than approved_at.")
        return self

    def canonical_payload(self) -> str:
        """Return deterministic canonical string representation for HMAC signing."""
        import json

        return json.dumps(
            [
                self.approval_id,
                self.approver,
                self.approved_action.value,
                self.environment.value,
                self.model_name,
                self.model_version,
                self.approved_at.astimezone(timezone.utc).isoformat(),
                self.expires_at.astimezone(timezone.utc).isoformat(),
            ],
            separators=(",", ":"),
        )


class RemediationPlan(BaseModel):
    """Actionable remediation plan derived from an IncidentDiagnosis."""

    model_config = ConfigDict(protected_namespaces=())

    plan_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    model_name: str = "default"
    model_version: str = "v1"
    environment: ExecutionEnvironment = ExecutionEnvironment.PRODUCTION
    affects_live_traffic: bool = True
    incident_summary: str
    recommended_action: RemediationActionType
    fallback_actions: list[RemediationActionType] = Field(default_factory=list)
    requires_approval: bool = True
    preconditions: list[str] = Field(default_factory=list)
    rationale: str = ""


class RemediationAuditRecord(BaseModel):
    """Audit log entry capturing remediation decision and execution outcome."""

    model_config = ConfigDict(protected_namespaces=())

    timestamp: datetime = Field(default_factory=utc_now)
    plan_id: str
    action: RemediationActionType
    requested_environment: ExecutionEnvironment
    effective_environment: ExecutionEnvironment
    affects_live_traffic: bool
    model_name: str
    model_version: str
    dry_run: bool
    approval_id: str | None = None
    approver: str | None = None
    status: str
    preconditions_met: bool
    verified: bool
    rolled_back: bool = False
    rollback_approval_required: bool = False
    checks: list[VerificationCheck] = Field(default_factory=list)
    message: str


class RemediationResult(BaseModel):
    """Execution and verification outcome of a remediation plan."""

    model_config = ConfigDict(protected_namespaces=())

    plan_id: str = ""
    action: RemediationActionType
    environment: ExecutionEnvironment = ExecutionEnvironment.PRODUCTION
    effective_environment: ExecutionEnvironment = ExecutionEnvironment.PRODUCTION
    affects_live_traffic: bool = True
    status: str  # dry_run_passed | notification_only | verified | rolled_back | verification_failed_rollback_required | blocked | failed
    dry_run: bool
    preconditions_met: bool
    verified: bool
    rolled_back: bool = False
    rollback_approval_required: bool = False
    rollback_plan: RemediationPlan | None = None
    approval_id: str | None = None
    approver: str | None = None
    checks: list[VerificationCheck] = Field(default_factory=list)
    message: str
