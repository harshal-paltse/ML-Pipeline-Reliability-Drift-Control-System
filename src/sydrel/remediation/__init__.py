"""Safe remediation and secure artifact loading module."""

from sydrel.remediation.engine import (
    RemediationExecutor,
    SafeArtifactLoader,
    UnsafeArtifactError,
    compute_sha256,
    sign_approval,
    verify_approval_signature,
)
from sydrel.remediation.models import (
    ExecutionEnvironment,
    RemediationActionType,
    RemediationApproval,
    RemediationAuditRecord,
    RemediationPlan,
    RemediationResult,
    VerificationCheck,
)

__all__ = [
    "ExecutionEnvironment",
    "RemediationActionType",
    "RemediationApproval",
    "RemediationAuditRecord",
    "RemediationExecutor",
    "RemediationPlan",
    "RemediationResult",
    "SafeArtifactLoader",
    "UnsafeArtifactError",
    "VerificationCheck",
    "compute_sha256",
    "sign_approval",
    "verify_approval_signature",
]
