"""Developer-first Python SDK for Sydrel reliability monitoring, gating, and diagnosis."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pandas as pd
from pydantic import BaseModel

from sydrel.adapters.io import load_dataframe
from sydrel.core.types import HealthReport, HealthWeights, ReferenceProfile, TaskType
from sydrel.diagnosis.engine import DiagnosisEngine
from sydrel.diagnosis.models import IncidentDiagnosis
from sydrel.drift.detectors import DriftConfig
from sydrel.drift.profile import build_reference_profile
from sydrel.health.scorer import evaluate_health
from sydrel.policy.engine import GateDecision, PolicyEngine
from sydrel.policy.schema import ReliabilityPolicy
from sydrel.quality.validator import QualityConfig
from sydrel.remediation.engine import RemediationExecutor
from sydrel.remediation.models import RemediationPlan


class CheckBundle(BaseModel):
    """Combined output of health evaluation, policy gating, diagnosis, and remediation plan."""

    report: HealthReport
    gate: GateDecision
    diagnosis: IncidentDiagnosis
    remediation_plan: RemediationPlan


class Monitor:
    """High-level SDK facade for monitoring ML pipelines without web/DB infrastructure."""

    def __init__(
        self,
        reference: ReferenceProfile | pd.DataFrame,
        *,
        policy: ReliabilityPolicy | None = None,
        model_name: str = "default",
        model_version: str = "v1",
        features: list[str] | None = None,
        task_type: TaskType = TaskType.CLASSIFICATION,
        drift_config: DriftConfig | None = None,
        quality_config: QualityConfig | None = None,
        weights: HealthWeights | None = None,
    ) -> None:
        if isinstance(reference, ReferenceProfile):
            self.reference = reference
        else:
            self.reference = build_reference_profile(
                reference,
                model_name=model_name,
                model_version=model_version,
                features=features,
                task_type=task_type,
            )
        self.policy = policy or ReliabilityPolicy(model_name=self.reference.model_name)
        self.drift_config = drift_config
        self.quality_config = quality_config
        self.weights = weights
        self._policy_engine = PolicyEngine()
        self._diagnosis_engine = DiagnosisEngine()
        self._remediation_executor = RemediationExecutor()

    @classmethod
    def from_files(
        cls,
        reference_path: str | Path,
        *,
        policy_path: str | Path | None = None,
        model_name: str = "default",
        model_version: str = "v1",
        features: list[str] | None = None,
    ) -> Monitor:
        p = Path(reference_path)
        if p.suffix.lower() == ".json":
            raw = p.read_text(encoding="utf-8")
            # Support either serialized ReferenceProfile or raw JSON dataset
            try:
                ref: ReferenceProfile | pd.DataFrame = ReferenceProfile.from_json(raw)
            except Exception:
                ref = load_dataframe(p)
        else:
            ref = load_dataframe(p)

        policy = ReliabilityPolicy.from_yaml(policy_path) if policy_path else None
        return cls(
            ref,
            policy=policy,
            model_name=model_name,
            model_version=model_version,
            features=features,
        )

    def save_reference(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.reference.to_json(), encoding="utf-8")
        return out

    def check(
        self,
        current: pd.DataFrame | str | Path,
        *,
        y_pred: Sequence | None = None,
        y_true: Sequence | None = None,
        confidences: Sequence[float] | None = None,
        y_prob: Sequence[float] | None = None,
        current_importances: dict[str, float] | None = None,
        strict_warnings: bool = False,
    ) -> CheckBundle:
        df = current if isinstance(current, pd.DataFrame) else load_dataframe(current)
        report = evaluate_health(
            df,
            self.reference,
            y_pred=y_pred,
            y_true=y_true,
            confidences=confidences,
            y_prob=y_prob,
            current_importances=current_importances,
            drift_config=self.drift_config,
            quality_config=self.quality_config,
            weights=self.weights,
            degraded_threshold=self.policy.health.min_score_warn,
            critical_threshold=self.policy.health.min_score_fail,
        )
        gate = self._policy_engine.evaluate(
            report, self.policy, strict_warnings=strict_warnings
        )
        diagnosis = self._diagnosis_engine.diagnose(report, reference=self.reference)
        remediation_plan = self._remediation_executor.plan(diagnosis, gate=gate)
        return CheckBundle(
            report=report,
            gate=gate,
            diagnosis=diagnosis,
            remediation_plan=remediation_plan,
        )
