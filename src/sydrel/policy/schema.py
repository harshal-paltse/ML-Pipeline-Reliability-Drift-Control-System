"""Declarative reliability policy schema (YAML/JSON/Python)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PolicyRule(BaseModel):
    """Custom declarative rule evaluated against flattened report metrics."""

    id: str
    metric: str
    operator: Literal["lt", "lte", "gt", "gte", "eq"]
    threshold: float
    action: Literal["warn", "fail"] = "fail"
    description: str = ""
    enabled: bool = True


class HealthPolicyConfig(BaseModel):
    min_score_warn: float = Field(
        default=80.0,
        ge=0.0,
        le=100.0,
        allow_inf_nan=False,
    )
    min_score_fail: float = Field(
        default=50.0,
        ge=0.0,
        le=100.0,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_health_threshold_order(self) -> HealthPolicyConfig:
        if self.min_score_fail > self.min_score_warn:
            raise ValueError("min_score_fail must be less than or equal to min_score_warn.")
        return self


class DriftPolicyConfig(BaseModel):
    max_drift_score_warn: float = Field(
        default=0.20,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )
    max_drift_score_fail: float = Field(
        default=0.50,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )
    max_feature_psi_warn: float = Field(
        default=0.15,
        ge=0.0,
        allow_inf_nan=False,
    )
    max_feature_psi_fail: float = Field(
        default=0.30,
        ge=0.0,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_psi_threshold_order(self) -> DriftPolicyConfig:
        if self.max_feature_psi_warn > self.max_feature_psi_fail:
            raise ValueError(
                "max_feature_psi_warn must be less than or equal to max_feature_psi_fail."
            )
        return self

    @model_validator(mode="after")
    def validate_drift_threshold_order(self) -> DriftPolicyConfig:
        if self.max_drift_score_warn > self.max_drift_score_fail:
            raise ValueError(
                "max_drift_score_warn must be less than or equal to max_drift_score_fail."
            )
        return self


class QualityPolicyConfig(BaseModel):
    require_valid_schema: bool = True
    fail_on_critical: bool = Field(
        default=True,
        description="Block the reliability gate on critical quality issues.",
    )
    max_failure_score_warn: float = Field(
        default=0.10,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )
    max_failure_score_fail: float = Field(
        default=0.30,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_quality_threshold_order(self) -> QualityPolicyConfig:
        if self.max_failure_score_warn > self.max_failure_score_fail:
            raise ValueError(
                "max_failure_score_warn must be less than or equal to max_failure_score_fail."
            )
        return self


class PerformancePolicyConfig(BaseModel):
    min_avg_confidence_warn: float = Field(
        default=0.65,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )
    min_avg_confidence_fail: float = Field(
        default=0.50,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )
    min_accuracy_fail: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )
    max_accuracy_drop_fail: float | None = Field(
        default=0.05,
        allow_inf_nan=False,
    )
    max_ece_warn: float | None = Field(
        default=0.10,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_confidence_threshold_order(self) -> PerformancePolicyConfig:
        if self.min_avg_confidence_fail > self.min_avg_confidence_warn:
            raise ValueError(
                "min_avg_confidence_fail must be less than or equal to min_avg_confidence_warn."
            )
        return self


class ReliabilityPolicy(BaseModel):
    """Top-level Sydrel reliability policy specification."""

    model_config = ConfigDict(protected_namespaces=())

    version: str = "1.0"
    name: str = "default-reliability-policy"
    description: str = "Default ML reliability SLOs and CI gate thresholds."
    model_name: str | None = None
    health: HealthPolicyConfig = Field(default_factory=HealthPolicyConfig)
    drift: DriftPolicyConfig = Field(default_factory=DriftPolicyConfig)
    quality: QualityPolicyConfig = Field(default_factory=QualityPolicyConfig)
    performance: PerformancePolicyConfig = Field(default_factory=PerformancePolicyConfig)
    custom_rules: list[PolicyRule] = Field(default_factory=list)

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.model_dump(mode="json"), sort_keys=False)

    @classmethod
    def from_yaml(cls, source: str | Path) -> ReliabilityPolicy:
        if isinstance(source, Path) or (
            isinstance(source, str) and "\n" not in source and Path(source).exists()
        ):
            raw = Path(source).read_text(encoding="utf-8")
        else:
            raw = str(source)
        return cls.from_yaml_text(raw)

    @classmethod
    def from_yaml_text(cls, content: str) -> ReliabilityPolicy:
        """Parse YAML content without accessing the filesystem."""
        data = yaml.safe_load(content)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ValueError("Policy YAML must contain a mapping.")
        return cls.model_validate(data)
