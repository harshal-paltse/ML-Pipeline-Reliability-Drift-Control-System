"""Regression coverage for mixed-signal remediation planning."""

import pandas as pd
import pytest

from sydrel import GateStatus, Monitor, ReliabilityPolicy
from sydrel.diagnosis.models import IncidentDiagnosis, RootCauseCategory
from sydrel.remediation.engine import RemediationExecutor
from sydrel.remediation.models import ExecutionEnvironment, RemediationActionType


def make_hypothesis(
    category: RootCauseCategory,
    *,
    evidence: bool,
) -> dict:
    evidence_items = []

    if evidence:
        signal = (
            "data_quality"
            if category
            in (
                RootCauseCategory.SCHEMA_DRIFT,
                RootCauseCategory.UPSTREAM_DATA_CORRUPTION,
            )
            else "drift"
        )

        evidence_items.append(
            {
                "signal": signal,
                "metric": "input_validation",
                "observed": 1.0,
                "expected_or_threshold": 0.05,
                "weight": 0.6,
                "detail": "Synthetic regression evidence requiring review.",
            }
        )

    return {
        "category": category.value,
        "confidence": 0.8,
        "severity": "high",
        "summary": "Synthetic diagnostic hypothesis.",
        "affected_features": ["income"],
        "evidence": evidence_items,
        "recommended_actions": ["Investigate the diagnostic evidence."],
    }


def make_diagnosis(
    primary: RootCauseCategory = RootCauseCategory.COVARIATE_SHIFT,
    secondary: RootCauseCategory | None = None,
    *,
    secondary_evidence: bool = True,
) -> IncidentDiagnosis:
    incident = primary != RootCauseCategory.NOMINAL

    primary_cause = make_hypothesis(primary, evidence=incident)
    hypotheses = [primary_cause]

    if secondary is not None:
        hypotheses.append(make_hypothesis(secondary, evidence=secondary_evidence))

    return IncidentDiagnosis.model_validate(
        {
            "timestamp": "2026-01-01T00:00:00Z",
            "model_name": "regression-model",
            "model_version": "v1",
            "health_score": 42.0 if incident else 98.2,
            "health_status": "critical" if incident else "healthy",
            "is_incident": incident,
            "primary_cause": primary_cause,
            "hypotheses": hypotheses,
            "narrative": "Synthetic regression diagnosis.",
        }
    )


@pytest.mark.parametrize(
    ("secondary", "evidence", "expected"),
    [
        (None, False, RemediationActionType.TRIGGER_RETRAINING),
        (
            RootCauseCategory.UPSTREAM_DATA_CORRUPTION,
            True,
            RemediationActionType.QUARANTINE_BATCH,
        ),
        (
            RootCauseCategory.SCHEMA_DRIFT,
            True,
            RemediationActionType.QUARANTINE_BATCH,
        ),
        (
            RootCauseCategory.UPSTREAM_DATA_CORRUPTION,
            False,
            RemediationActionType.TRIGGER_RETRAINING,
        ),
        (
            RootCauseCategory.SCHEMA_DRIFT,
            False,
            RemediationActionType.TRIGGER_RETRAINING,
        ),
        (
            RootCauseCategory.CALIBRATION_DECAY,
            True,
            RemediationActionType.TRIGGER_RETRAINING,
        ),
    ],
)
def test_covariate_shift_considers_integrity_evidence(
    secondary,
    evidence,
    expected,
):
    diagnosis = make_diagnosis(
        secondary=secondary,
        secondary_evidence=evidence,
    )
    before = diagnosis.model_dump(mode="json")
    executor = RemediationExecutor()

    plan = executor.plan(diagnosis)

    assert plan.recommended_action == expected
    assert diagnosis.model_dump(mode="json") == before
    assert executor.audit_log == []
    assert plan.requires_approval
    assert "clean covariate shift" not in plan.rationale.lower()


@pytest.mark.parametrize(
    ("primary", "expected"),
    [
        (RootCauseCategory.NOMINAL, RemediationActionType.NOTIFY_ONLY),
        (
            RootCauseCategory.SCHEMA_DRIFT,
            RemediationActionType.QUARANTINE_BATCH,
        ),
        (
            RootCauseCategory.UPSTREAM_DATA_CORRUPTION,
            RemediationActionType.QUARANTINE_BATCH,
        ),
        (
            RootCauseCategory.CONCEPT_DRIFT,
            RemediationActionType.ROLLBACK_MODEL,
        ),
        (
            RootCauseCategory.CALIBRATION_DECAY,
            RemediationActionType.RECALIBRATE_PROBABILITIES,
        ),
    ],
)
def test_existing_primary_category_behavior_is_preserved(primary, expected):
    diagnosis = make_diagnosis(primary=primary)

    plan = RemediationExecutor().plan(diagnosis)

    assert plan.recommended_action == expected


@pytest.mark.parametrize(
    ("environment", "live_traffic", "effective", "requires_approval"),
    [
        (
            ExecutionEnvironment.PRODUCTION,
            True,
            ExecutionEnvironment.PRODUCTION,
            True,
        ),
        (
            ExecutionEnvironment.CANARY,
            False,
            ExecutionEnvironment.CANARY,
            True,
        ),
        (
            ExecutionEnvironment.SANDBOX,
            True,
            ExecutionEnvironment.PRODUCTION,
            True,
        ),
        (
            ExecutionEnvironment.SANDBOX,
            False,
            ExecutionEnvironment.SANDBOX,
            False,
        ),
    ],
)
def test_mixed_signal_plans_preserve_environment_controls(
    environment,
    live_traffic,
    effective,
    requires_approval,
):
    diagnosis = make_diagnosis(secondary=RootCauseCategory.UPSTREAM_DATA_CORRUPTION)

    plan = RemediationExecutor().plan(
        diagnosis,
        environment=environment,
        affects_live_traffic=live_traffic,
    )

    assert plan.recommended_action == RemediationActionType.QUARANTINE_BATCH
    assert plan.environment == effective
    assert plan.affects_live_traffic == live_traffic
    assert plan.requires_approval == requires_approval


def test_sdk_mixed_signal_recommendation_preserves_gate_and_diagnosis():
    reference = pd.DataFrame(
        {
            "income": [50000 + (i % 10) * 1000 for i in range(200)],
            "age": [25 + (i % 20) for i in range(200)],
        }
    )

    current = pd.DataFrame(
        {
            "income": [50000 + (i % 10) * 1000 for i in range(120)],
            "age": [25 + (i % 20) for i in range(120)],
        }
    )

    monitor = Monitor(
        reference,
        policy=ReliabilityPolicy(model_name="release-audit"),
        model_name="release-audit",
        model_version="v1",
    )

    labels = [i % 2 for i in range(120)]

    healthy = monitor.check(
        current,
        y_pred=labels,
        y_true=labels,
        confidences=[0.91] * 120,
    )

    assert healthy.gate.status == GateStatus.PASS
    assert healthy.gate.exit_code == 0
    assert not healthy.diagnosis.is_incident
    assert healthy.remediation_plan.recommended_action == RemediationActionType.NOTIFY_ONLY

    degraded = current.copy()
    degraded["income"] += 100000
    degraded["age"] += 50

    result = monitor.check(
        degraded,
        y_pred=[1 - label for label in labels],
        y_true=labels,
        confidences=[0.10] * 120,
    )

    assert result.gate.status == GateStatus.FAIL
    assert result.gate.exit_code == 1
    assert result.diagnosis.is_incident
    assert result.diagnosis.primary_cause is not None
    assert result.diagnosis.primary_cause.category == RootCauseCategory.COVARIATE_SHIFT

    assert any(
        hypothesis.category == RootCauseCategory.UPSTREAM_DATA_CORRUPTION
        and bool(hypothesis.evidence)
        for hypothesis in result.diagnosis.hypotheses
    )

    assert result.remediation_plan.recommended_action == RemediationActionType.QUARANTINE_BATCH
    assert result.remediation_plan.requires_approval
