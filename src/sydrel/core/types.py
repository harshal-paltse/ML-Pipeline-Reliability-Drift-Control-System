"""Core typed data models for Sydrel reliability assessments."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskType(str, Enum):
    CLASSIFICATION = "classification"
    REGRESSION = "regression"


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"


class GateStatus(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"


class FeatureProfile(BaseModel):
    """Statistical summary of a single feature computed from reference data."""

    name: str
    dtype: Literal["numeric", "categorical"]
    count: int = 0
    null_rate: float = 0.0
    unique_count: int = 0
    # Numeric summaries
    mean: float | None = None
    std: float | None = None
    min: float | None = None
    max: float | None = None
    quantiles: dict[str, float] = Field(default_factory=dict)
    bin_edges: list[float] = Field(default_factory=list)
    bin_proportions: list[float] = Field(default_factory=list)
    sample_values: list[float] = Field(default_factory=list)
    # Categorical summaries
    category_proportions: dict[str, float] = Field(default_factory=dict)


class ReferenceProfile(BaseModel):
    """Serializable baseline profile for drift, quality, and performance comparison."""

    model_config = ConfigDict(protected_namespaces=())

    schema_version: str = "1.0"
    model_name: str = "default"
    model_version: str = "v1"
    task_type: TaskType = TaskType.CLASSIFICATION
    target_column: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    row_count: int = 0
    features: dict[str, FeatureProfile] = Field(default_factory=dict)
    baseline_metrics: dict[str, float] = Field(default_factory=dict)
    baseline_importances: dict[str, float] = Field(default_factory=dict)

    @property
    def feature_names(self) -> list[str]:
        return list(self.features.keys())

    def to_json(self, indent: int = 2) -> str:
        return self.model_dump_json(indent=indent)

    @classmethod
    def from_json(cls, raw: str) -> ReferenceProfile:
        return cls.model_validate_json(raw)


class FeatureDriftResult(BaseModel):
    """Per-feature statistical drift result."""

    feature: str
    dtype: Literal["numeric", "categorical"]
    method: str
    statistic: float = 0.0
    p_value: float = 1.0
    adjusted_p_value: float | None = None
    psi: float = 0.0
    effect_size: float = 0.0
    mean_diff: float = 0.0
    is_drifted: bool = False
    severity: Severity = Severity.INFO
    sample_count: int = 0
    details: dict[str, Any] = Field(default_factory=dict)


class DriftReport(BaseModel):
    """Aggregate dataset drift evaluation report."""

    drift_score: float = Field(default=0.0, ge=0.0, le=1.0)
    drifted_features: list[str] = Field(default_factory=list)
    total_features: int = 0
    method: str = "ks+psi"
    sample_count: int = 0
    features: list[FeatureDriftResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class FeatureQualityIssue(BaseModel):
    """Detected data quality or schema violation on a feature or batch."""

    feature: str
    issue_type: Literal[
        "missing_column",
        "high_null_rate",
        "constant_feature",
        "dtype_mismatch",
        "out_of_range",
        "unseen_categories",
        "empty_batch",
    ]
    severity: Severity
    value: float | str | None = None
    threshold: float | str | None = None
    message: str


class QualityReport(BaseModel):
    """Data quality & schema validation report."""

    failure_score: float = Field(default=0.0, ge=0.0, le=1.0)
    row_count: int = 0
    schema_valid: bool = True
    issues: list[FeatureQualityIssue] = Field(default_factory=list)
    feature_failures: dict[str, bool] = Field(default_factory=dict)
    null_rates: dict[str, float] = Field(default_factory=dict)


class PerformanceReport(BaseModel):
    """Supervised performance, confidence, calibration, and importance stability report."""

    task_type: TaskType = TaskType.CLASSIFICATION
    total_predictions: int = 0
    labeled_count: int = 0
    metrics: dict[str, float] = Field(default_factory=dict)
    confidence_metrics: dict[str, float] = Field(default_factory=dict)
    calibration_metrics: dict[str, float] = Field(default_factory=dict)
    baseline_deltas: dict[str, float] = Field(default_factory=dict)
    importance_score: float = Field(default=1.0, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)


class HealthWeights(BaseModel):
    """Weights for the composite reliability health score."""

    drift: float = 0.40
    quality: float = 0.30
    confidence: float = 0.20
    importance: float = 0.10

    @model_validator(mode="after")
    def _validate_sum(self) -> HealthWeights:
        total = self.drift + self.quality + self.confidence + self.importance
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"HealthWeights must sum to 1.0 (got {total:.4f}).")
        return self


class HealthReport(BaseModel):
    """Unified reliability assessment report produced by the core engine."""

    model_config = ConfigDict(protected_namespaces=())

    timestamp: datetime = Field(default_factory=utc_now)
    model_name: str = "default"
    model_version: str = "v1"
    health_score: float = Field(ge=0.0, le=100.0)
    status: HealthStatus
    drift: DriftReport
    quality: QualityReport
    performance: PerformanceReport
    warnings: list[str] = Field(default_factory=list)
