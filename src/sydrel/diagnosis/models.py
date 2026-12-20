"""Typed models for evidence-based incident diagnosis."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from sydrel.core.types import HealthStatus, Severity, utc_now


class RootCauseCategory(str, Enum):
    UPSTREAM_DATA_CORRUPTION = "upstream_data_corruption"
    SCHEMA_DRIFT = "schema_drift"
    COVARIATE_SHIFT = "covariate_shift"
    CONCEPT_DRIFT = "concept_drift"
    CALIBRATION_DECAY = "calibration_decay"
    FEATURE_IMPORTANCE_SHIFT = "feature_importance_shift"
    NOMINAL = "nominal"


class EvidenceItem(BaseModel):
    """Single quantitative piece of evidence supporting a diagnosis hypothesis."""

    signal: str
    metric: str
    observed: float | str | bool
    expected_or_threshold: float | str | bool
    weight: float = Field(ge=0.0, le=1.0)
    detail: str


class DiagnosisHypothesis(BaseModel):
    """Ranked root-cause hypothesis backed by correlated evidence."""

    category: RootCauseCategory
    confidence: float = Field(ge=0.0, le=1.0)
    severity: Severity
    summary: str
    affected_features: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)


class IncidentDiagnosis(BaseModel):
    """Full evidence-based diagnosis report for a model reliability snapshot."""

    model_config = ConfigDict(protected_namespaces=())

    timestamp: datetime = Field(default_factory=utc_now)
    model_name: str
    model_version: str
    health_score: float
    health_status: HealthStatus
    is_incident: bool
    primary_cause: DiagnosisHypothesis | None = None
    hypotheses: list[DiagnosisHypothesis] = Field(default_factory=list)
    narrative: str = ""
