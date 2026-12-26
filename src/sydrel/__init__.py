"""
Sydrel — The Reliability Layer for AI.

Standalone ML reliability core engine, SDK, policy engine, incident diagnosis,
and safe verified remediation.
"""

from sydrel.core.types import (
    DriftReport,
    FeatureDriftResult,
    FeatureProfile,
    FeatureQualityIssue,
    GateStatus,
    HealthReport,
    HealthStatus,
    HealthWeights,
    PerformanceReport,
    QualityReport,
    ReferenceProfile,
    Severity,
    TaskType,
)
from sydrel.diagnosis import (
    DiagnosisEngine,
    DiagnosisHypothesis,
    EvidenceItem,
    IncidentDiagnosis,
    RootCauseCategory,
)
from sydrel.drift import DriftConfig, build_reference_profile, detect_drift
from sydrel.health import compute_health_score, evaluate_health
from sydrel.performance import compute_importance_similarity, evaluate_performance
from sydrel.policy import GateDecision, PolicyEngine, PolicyRule, ReliabilityPolicy
from sydrel.quality import QualityConfig, validate_batch_quality
from sydrel.remediation import (
    ExecutionEnvironment,
    RemediationActionType,
    RemediationApproval,
    RemediationAuditRecord,
    RemediationExecutor,
    RemediationPlan,
    RemediationResult,
    SafeArtifactLoader,
    UnsafeArtifactError,
    VerificationCheck,
    sign_approval,
)
from sydrel.sdk import CheckBundle, Monitor

__version__ = "0.2.2"

__all__ = [
    "__version__",
    "CheckBundle",
    "DiagnosisEngine",
    "DiagnosisHypothesis",
    "DriftConfig",
    "DriftReport",
    "EvidenceItem",
    "ExecutionEnvironment",
    "FeatureDriftResult",
    "FeatureProfile",
    "FeatureQualityIssue",
    "GateDecision",
    "GateStatus",
    "HealthReport",
    "HealthStatus",
    "HealthWeights",
    "IncidentDiagnosis",
    "Monitor",
    "PerformanceReport",
    "PolicyEngine",
    "PolicyRule",
    "QualityConfig",
    "QualityReport",
    "ReferenceProfile",
    "ReliabilityPolicy",
    "RemediationActionType",
    "RemediationApproval",
    "RemediationAuditRecord",
    "RemediationExecutor",
    "RemediationPlan",
    "RemediationResult",
    "RootCauseCategory",
    "SafeArtifactLoader",
    "Severity",
    "TaskType",
    "UnsafeArtifactError",
    "VerificationCheck",
    "build_reference_profile",
    "compute_health_score",
    "compute_importance_similarity",
    "detect_drift",
    "evaluate_health",
    "evaluate_performance",
    "sign_approval",
    "validate_batch_quality",
]
