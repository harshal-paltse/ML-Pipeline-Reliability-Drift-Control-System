"""Tests for policy engine, evidence-based diagnosis, and human-authorized remediation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sydrel import (
    DiagnosisEngine,
    ExecutionEnvironment,
    GateStatus,
    PolicyEngine,
    PolicyRule,
    ReliabilityPolicy,
    RemediationActionType,
    RemediationApproval,
    RemediationExecutor,
    RemediationPlan,
    RootCauseCategory,
    SafeArtifactLoader,
    UnsafeArtifactError,
    VerificationCheck,
    build_reference_profile,
    evaluate_health,
    sign_approval,
)

_TEST_SIGNING_KEY = "test-remediation-signing-key-32-bytes-minimum"


def _baseline_ref():
    rng = np.random.default_rng(7)
    df = pd.DataFrame(
        {
            "f1": rng.normal(0, 1, 300),
            "f2": rng.normal(100, 15, 300),
        }
    )
    return build_reference_profile(
        df,
        model_name="fraud-detector",
        model_version="v1",
        baseline_metrics={"accuracy": 0.95},
        baseline_importances={"f1": 0.7, "f2": 0.3},
    )


def _concept_drift_diagnosis():
    ref = _baseline_ref()
    rng = np.random.default_rng(20)
    clean = pd.DataFrame({"f1": rng.normal(0, 1, 100), "f2": rng.normal(100, 15, 100)})
    rep = evaluate_health(
        clean,
        ref,
        y_pred=[1] * 100,
        y_true=[0] * 25 + [1] * 75,
        confidences=[0.90] * 100,
    )
    return DiagnosisEngine().diagnose(rep, reference=ref)


def _make_signed_approval(
    *,
    approval_id: str = "apr-001",
    approver: str = "alice@sydrel.dev",
    action: RemediationActionType = RemediationActionType.ROLLBACK_MODEL,
    environment: ExecutionEnvironment = ExecutionEnvironment.PRODUCTION,
    model_name: str = "fraud-detector",
    model_version: str = "v1",
    now: datetime | None = None,
    ttl_minutes: int = 30,
    signing_key: str = _TEST_SIGNING_KEY,
) -> RemediationApproval:
    ts = now or datetime.now(timezone.utc)
    apr = RemediationApproval(
        approval_id=approval_id,
        approver=approver,
        approved_action=action,
        environment=environment,
        model_name=model_name,
        model_version=model_version,
        approved_at=ts,
        expires_at=ts + timedelta(minutes=ttl_minutes),
    )
    return sign_approval(apr, signing_key)


def test_policy_yaml_roundtrip_and_custom_rule():
    pol = ReliabilityPolicy(
        name="prod-slo",
        custom_rules=[
            PolicyRule(
                id="max_f1_psi",
                metric="feature.f1.psi",
                operator="lte",
                threshold=0.20,
                action="fail",
            )
        ],
    )
    loaded = ReliabilityPolicy.from_yaml(pol.to_yaml())
    assert loaded.name == "prod-slo"
    assert len(loaded.custom_rules) == 1

    ref = _baseline_ref()
    rng = np.random.default_rng(8)
    shifted = pd.DataFrame({"f1": rng.normal(4.0, 1.0, 200), "f2": rng.normal(100, 15, 200)})
    report = evaluate_health(shifted, ref, confidences=[0.85] * 200)
    decision = PolicyEngine().evaluate(report, loaded)
    assert decision.status == GateStatus.FAIL
    assert decision.exit_code == 1
    assert "Sydrel Reliability Gate: **FAIL**" in decision.to_markdown()


def test_diagnosis_identifies_schema_corruption_covariate_and_concept_drift():
    ref = _baseline_ref()
    diag_engine = DiagnosisEngine()

    # 1. Schema drift (missing column)
    missing_col = pd.DataFrame({"f1": np.linspace(0, 1, 100)})
    d_schema = diag_engine.diagnose(evaluate_health(missing_col, ref), reference=ref)
    assert d_schema.primary_cause is not None
    assert d_schema.primary_cause.category == RootCauseCategory.SCHEMA_DRIFT

    # 2. Upstream data corruption (null spike)
    null_spike = pd.DataFrame(
        {"f1": [np.nan] * 90 + list(np.linspace(0, 1, 10)), "f2": np.linspace(80, 120, 100)}
    )
    d_corrupt = diag_engine.diagnose(evaluate_health(null_spike, ref), reference=ref)
    assert d_corrupt.primary_cause is not None
    assert d_corrupt.primary_cause.category == RootCauseCategory.UPSTREAM_DATA_CORRUPTION

    # 3. Clean covariate shift
    rng = np.random.default_rng(12)
    cov_shift = pd.DataFrame({"f1": rng.normal(5.0, 1.0, 200), "f2": rng.normal(150, 15, 200)})
    d_cov = diag_engine.diagnose(
        evaluate_health(cov_shift, ref, confidences=[0.85] * 200), reference=ref
    )
    assert d_cov.primary_cause is not None
    assert d_cov.primary_cause.category == RootCauseCategory.COVARIATE_SHIFT

    # 4. Concept drift (clean features, sharp accuracy drop, high confidence)
    clean = pd.DataFrame({"f1": rng.normal(0, 1, 100), "f2": rng.normal(100, 15, 100)})
    rep_concept = evaluate_health(
        clean,
        ref,
        y_pred=[1] * 100,
        y_true=[0] * 30 + [1] * 70,  # 0.70 accuracy vs 0.95 baseline
        confidences=[0.90] * 100,
    )
    d_concept = diag_engine.diagnose(rep_concept, reference=ref)
    assert d_concept.primary_cause is not None
    assert d_concept.primary_cause.category == RootCauseCategory.CONCEPT_DRIFT


def test_production_disabled_without_trusted_authorizer_but_dry_run_and_plan_work():
    diag = _concept_drift_diagnosis()
    exec_no_auth = RemediationExecutor()
    assert exec_no_auth.has_trusted_authorizer is False

    plan = exec_no_auth.plan(diag)
    assert plan.recommended_action == RemediationActionType.ROLLBACK_MODEL
    assert plan.environment == ExecutionEnvironment.PRODUCTION
    assert plan.requires_approval is True

    # Dry-run remains available and does not mutate
    applied = {"called": False}
    dry = exec_no_auth.execute(
        plan, dry_run=True, apply_fn=lambda: applied.update({"called": True}) or True
    )
    assert dry.status == "dry_run_passed"
    assert applied["called"] is False

    # Live production execution blocked when no trusted authorizer is configured
    apr = _make_signed_approval()
    blocked = exec_no_auth.execute(
        plan,
        dry_run=False,
        approval=apr,
        approved=True,
        apply_fn=lambda: applied.update({"called": True}) or True,
    )
    assert blocked.status == "blocked"
    assert applied["called"] is False
    assert len(exec_no_auth.audit_log) == 2


def test_production_authorization_blocks_missing_boolean_expired_mismatched_and_reused_approvals():
    diag = _concept_drift_diagnosis()
    now = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
    exec_engine = RemediationExecutor(signing_key=_TEST_SIGNING_KEY, clock=lambda: now)
    plan = exec_engine.plan(diag, environment=ExecutionEnvironment.PRODUCTION)

    mutated = {"count": 0}

    def _apply() -> bool:
        mutated["count"] += 1
        return True

    # 1. Missing approval
    r_missing = exec_engine.execute(plan, dry_run=False, apply_fn=_apply)
    assert r_missing.status == "blocked"

    # 2. Caller-supplied approved=True boolean alone is NOT trusted
    r_bool = exec_engine.execute(plan, dry_run=False, approved=True, apply_fn=_apply)
    assert r_bool.status == "blocked"

    # 3. Expired approval rejected
    expired = _make_signed_approval(
        approval_id="apr-exp",
        now=now - timedelta(hours=2),
        ttl_minutes=30,
    )
    r_exp = exec_engine.execute(plan, dry_run=False, approval=expired, apply_fn=_apply)
    assert r_exp.status == "blocked"
    assert "expired" in r_exp.message.lower()

    # 4. Approval for another model / version rejected
    other_model = _make_signed_approval(
        approval_id="apr-other-model",
        model_name="other-model",
        model_version="v1",
        now=now,
    )
    assert (
        exec_engine.execute(plan, dry_run=False, approval=other_model, apply_fn=_apply).status
        == "blocked"
    )

    other_ver = _make_signed_approval(
        approval_id="apr-other-ver",
        model_name="fraud-detector",
        model_version="v99",
        now=now,
    )
    assert (
        exec_engine.execute(plan, dry_run=False, approval=other_ver, apply_fn=_apply).status
        == "blocked"
    )

    # 5. Approval for unrelated action rejected
    wrong_action = _make_signed_approval(
        approval_id="apr-wrong-act",
        action=RemediationActionType.TRIGGER_RETRAINING,
        now=now,
    )
    assert (
        exec_engine.execute(plan, dry_run=False, approval=wrong_action, apply_fn=_apply).status
        == "blocked"
    )

    # 6. Sandbox approval cannot authorize production
    sandbox_apr = _make_signed_approval(
        approval_id="apr-sandbox",
        environment=ExecutionEnvironment.SANDBOX,
        now=now,
    )
    assert (
        exec_engine.execute(plan, dry_run=False, approval=sandbox_apr, apply_fn=_apply).status
        == "blocked"
    )

    # 7. Automated approver identity rejected at schema validation
    with pytest.raises(ValueError, match="human"):
        RemediationApproval(
            approval_id="apr-bot",
            approver="auto",
            approved_action=RemediationActionType.ROLLBACK_MODEL,
            environment=ExecutionEnvironment.PRODUCTION,
            model_name="fraud-detector",
            model_version="v1",
            approved_at=now,
            expires_at=now + timedelta(minutes=10),
        )

    assert mutated["count"] == 0

    # 8. Valid signed approval succeeds once and cannot be reused
    valid = _make_signed_approval(approval_id="apr-valid", now=now)
    r_ok = exec_engine.execute(
        plan,
        dry_run=False,
        approval=valid,
        apply_fn=_apply,
        verify_fn=lambda: [
            VerificationCheck(
                name="health",
                passed=True,
                detail="Simulated health verification passed",
            )
        ],
    )
    assert r_ok.status == "verified"
    assert r_ok.approver == "alice@sydrel.dev"
    assert mutated["count"] == 1

    r_replay = exec_engine.execute(plan, dry_run=False, approval=valid, apply_fn=_apply)
    assert r_replay.status == "blocked"
    assert "already been consumed" in r_replay.message
    assert mutated["count"] == 1


def test_production_quarantine_and_live_traffic_sandbox_require_authorization():
    ref = _baseline_ref()
    null_spike = pd.DataFrame(
        {"f1": [np.nan] * 90 + list(np.linspace(0, 1, 10)), "f2": np.linspace(80, 120, 100)}
    )
    diag = DiagnosisEngine().diagnose(evaluate_health(null_spike, ref), reference=ref)

    now = datetime.now(timezone.utc)
    exec_engine = RemediationExecutor(signing_key=_TEST_SIGNING_KEY, clock=lambda: now)

    # Production quarantine requires explicit authorization
    prod_q_plan = exec_engine.plan(diag, environment=ExecutionEnvironment.PRODUCTION)
    assert prod_q_plan.recommended_action == RemediationActionType.QUARANTINE_BATCH
    assert prod_q_plan.requires_approval is True
    assert exec_engine.execute(prod_q_plan, dry_run=False, approved=True).status == "blocked"

    # Sandbox marked affects_live_traffic=True is treated as production
    live_sandbox_plan = exec_engine.plan(
        diag,
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=True,
    )
    assert live_sandbox_plan.environment == ExecutionEnvironment.PRODUCTION
    assert exec_engine.execute(live_sandbox_plan, dry_run=False, approved=True).status == "blocked"

    # Production deployment also requires explicit authorization
    deploy_plan = RemediationPlan(
        model_name="fraud-detector",
        model_version="v2",
        environment=ExecutionEnvironment.PRODUCTION,
        affects_live_traffic=True,
        incident_summary="Candidate promotion",
        recommended_action=RemediationActionType.DEPLOY_MODEL,
    )
    assert exec_engine.execute(deploy_plan, dry_run=False, approved=True).status == "blocked"


def test_sandbox_allows_auto_rollback_while_production_stops_and_requests_rollback_approval():
    diag = _concept_drift_diagnosis()
    now = datetime.now(timezone.utc)
    exec_engine = RemediationExecutor(signing_key=_TEST_SIGNING_KEY, clock=lambda: now)

    # 1. Isolated sandbox (affects_live_traffic=False) permits automatic rollback on verify failure
    sandbox_plan = exec_engine.plan(
        diag,
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=False,
    )
    assert sandbox_plan.environment == ExecutionEnvironment.SANDBOX
    sandbox_rb = {"called": False}

    res_sandbox = exec_engine.execute(
        sandbox_plan,
        dry_run=False,
        apply_fn=lambda: True,
        verify_fn=lambda: [
            VerificationCheck(name="sandbox_smoke", passed=False, detail="Smoke check failed")
        ],
        rollback_fn=lambda: sandbox_rb.update({"called": True}) or True,
    )
    assert res_sandbox.status == "rolled_back"
    assert res_sandbox.rolled_back is True
    assert sandbox_rb["called"] is True

    # 2. Production failed verification must NOT auto-rollback; must stop and emit rollback_plan
    prod_plan = RemediationPlan(
        model_name="fraud-detector",
        model_version="v2",
        environment=ExecutionEnvironment.PRODUCTION,
        affects_live_traffic=True,
        incident_summary="Deploy v2",
        recommended_action=RemediationActionType.DEPLOY_MODEL,
    )
    apr = _make_signed_approval(
        approval_id="apr-deploy-v2",
        action=RemediationActionType.DEPLOY_MODEL,
        environment=ExecutionEnvironment.PRODUCTION,
        model_name="fraud-detector",
        model_version="v2",
        now=now,
    )
    prod_rb = {"called": False}
    res_prod = exec_engine.execute(
        prod_plan,
        dry_run=False,
        approval=apr,
        apply_fn=lambda: True,
        verify_fn=lambda: [
            VerificationCheck(name="canary_slo", passed=False, detail="Accuracy dropped below SLO")
        ],
        rollback_fn=lambda: prod_rb.update({"called": True}) or True,
    )
    assert res_prod.status == "verification_failed_rollback_required"
    assert res_prod.verified is False
    assert res_prod.rolled_back is False
    assert res_prod.rollback_approval_required is True
    assert res_prod.rollback_plan is not None
    assert res_prod.rollback_plan.recommended_action == RemediationActionType.ROLLBACK_MODEL
    assert res_prod.rollback_plan.requires_approval is True
    assert prod_rb["called"] is False
    assert exec_engine.audit_log[-1].status == "verification_failed_rollback_required"


def test_safe_artifact_loader_blocks_pickle_and_checks_sha256(tmp_path: Path):
    loader = SafeArtifactLoader()
    pkl = tmp_path / "malicious.pkl"
    pkl.write_bytes(b"not-a-safe-artifact")

    with pytest.raises(UnsafeArtifactError):
        loader.load(pkl)

    cfg = tmp_path / "metadata.json"
    cfg.write_text('{"model": "safe"}', encoding="utf-8")
    assert loader.load(cfg) == {"model": "safe"}

    with pytest.raises(UnsafeArtifactError):
        loader.load(cfg, expected_sha256="0" * 64)


@pytest.mark.parametrize("extension", [".pkl", ".pickle", ".joblib"])
def test_unsafe_artifact_requires_checksum(tmp_path, monkeypatch, extension):
    import sys
    from unittest.mock import Mock

    artifact = tmp_path / f"model{extension}"
    artifact.write_bytes(b"test-artifact")
    mock_joblib = Mock()
    monkeypatch.setitem(sys.modules, "joblib", mock_joblib)

    with pytest.raises(UnsafeArtifactError):
        SafeArtifactLoader().load(artifact, allow_unsafe_pickle=True)

    mock_joblib.load.assert_not_called()


@pytest.mark.parametrize("checksum", ["", "abc", "z" * 64, "0" * 63, "0" * 65])
def test_artifact_rejects_invalid_checksum(tmp_path, checksum):
    artifact = tmp_path / "metadata.json"
    artifact.write_text('{"model": "safe"}', encoding="utf-8")

    with pytest.raises(UnsafeArtifactError):
        SafeArtifactLoader().load(artifact, expected_sha256=checksum)


def test_unsafe_artifact_rejects_checksum_mismatch(tmp_path, monkeypatch):
    import sys
    from unittest.mock import Mock

    artifact = tmp_path / "model.joblib"
    artifact.write_bytes(b"test-artifact")
    mock_joblib = Mock()
    monkeypatch.setitem(sys.modules, "joblib", mock_joblib)

    with pytest.raises(UnsafeArtifactError):
        SafeArtifactLoader().load(
            artifact,
            expected_sha256="0" * 64,
            allow_unsafe_pickle=True,
        )

    mock_joblib.load.assert_not_called()


def test_trusted_artifact_with_valid_checksum(tmp_path, monkeypatch):
    import hashlib
    import sys
    from unittest.mock import Mock

    artifact = tmp_path / "model.joblib"
    content = b"trusted-test-artifact"
    artifact.write_bytes(content)
    checksum = hashlib.sha256(content).hexdigest()
    mock_joblib = Mock()
    mock_joblib.load.return_value = {"model": "verified"}
    monkeypatch.setitem(sys.modules, "joblib", mock_joblib)

    result = SafeArtifactLoader().load(
        artifact,
        expected_sha256=checksum,
        allow_unsafe_pickle=True,
    )

    assert result == {"model": "verified"}
    mock_joblib.load.assert_called_once()


def test_artifact_loader_uses_verified_bytes(tmp_path, monkeypatch):
    import hashlib
    import io
    import sys
    from unittest.mock import Mock

    artifact = tmp_path / "model.joblib"
    content = b"trusted-artifact"
    artifact.write_bytes(content)
    checksum = hashlib.sha256(content).hexdigest()

    def fake_load(stream):
        assert isinstance(stream, io.BytesIO)
        artifact.write_bytes(b"changed-artifact")
        assert stream.read() == content
        return {"verified": True}

    mock_joblib = Mock()
    mock_joblib.load.side_effect = fake_load
    monkeypatch.setitem(sys.modules, "joblib", mock_joblib)

    result = SafeArtifactLoader().load(
        artifact,
        expected_sha256=checksum,
        allow_unsafe_pickle=True,
    )

    assert result == {"verified": True}
    mock_joblib.load.assert_called_once()


def test_real_joblib_artifact_roundtrip(tmp_path):
    import hashlib

    joblib = pytest.importorskip("joblib")
    artifact = tmp_path / "trusted.joblib"
    data = {"model": "sydrel", "version": 1}

    joblib.dump(data, artifact)
    checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()

    loader = SafeArtifactLoader()

    assert (
        loader.load(
            artifact,
            expected_sha256=checksum.upper(),
            allow_unsafe_pickle=True,
        )
        == data
    )

    with pytest.raises(UnsafeArtifactError):
        loader.load(artifact, expected_sha256=checksum)


def test_real_skops_artifact_roundtrip(tmp_path):
    import hashlib
    import os

    try:
        from skops import io as skops_io
    except ImportError as exc:
        if os.environ.get("CI", "").lower() == "true":
            raise
        pytest.skip(f"Local skops import unavailable: {exc}")

    artifact = tmp_path / "trusted.skops"
    data = {"model": "sydrel", "version": 1}

    skops_io.dump(data, artifact)
    checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()

    assert (
        SafeArtifactLoader().load(
            artifact,
            expected_sha256=checksum,
        )
        == data
    )


def test_skops_rejects_untrusted_types(tmp_path, monkeypatch):
    import sys
    from types import ModuleType
    from unittest.mock import Mock

    artifact = tmp_path / "untrusted.skops"
    artifact.write_bytes(b"test-artifact")

    fake_skops = ModuleType("skops")
    fake_io = Mock()
    fake_io.get_untrusted_types.return_value = ["untrusted.CustomModel"]
    fake_skops.io = fake_io

    monkeypatch.setitem(sys.modules, "skops", fake_skops)
    monkeypatch.setitem(sys.modules, "skops.io", fake_io)

    with pytest.raises(UnsafeArtifactError, match="untrusted types"):
        SafeArtifactLoader().load(artifact)

    fake_io.loads.assert_not_called()


def test_artifact_rejects_unsupported_extension(tmp_path):
    artifact = tmp_path / "model.onnx"
    artifact.write_bytes(b"test-artifact")

    with pytest.raises(UnsafeArtifactError, match="Unsupported"):
        SafeArtifactLoader().load(artifact)


def test_production_environment_cannot_be_downgraded():
    from unittest.mock import Mock

    executor = RemediationExecutor()
    plan = executor.plan(
        _concept_drift_diagnosis(),
        environment=ExecutionEnvironment.PRODUCTION,
    )
    apply_fn = Mock(return_value=True)

    result = executor.execute(
        plan,
        dry_run=False,
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=False,
        apply_fn=apply_fn,
        verify_fn=lambda: [VerificationCheck(name="health", passed=True, detail="Passed")],
    )

    assert result.status == "blocked"
    apply_fn.assert_not_called()


def test_notify_only_never_mutates_state():
    from unittest.mock import Mock

    executor = RemediationExecutor()
    plan = RemediationPlan(
        model_name="fraud-detector",
        model_version="v1",
        environment=ExecutionEnvironment.PRODUCTION,
        affects_live_traffic=True,
        incident_summary="Notification only",
        recommended_action=RemediationActionType.NOTIFY_ONLY,
    )

    apply_fn = Mock(return_value=True)
    rollback_fn = Mock(return_value=True)

    executor.execute(
        plan,
        dry_run=False,
        apply_fn=apply_fn,
        rollback_fn=rollback_fn,
    )

    apply_fn.assert_not_called()
    rollback_fn.assert_not_called()


def test_mutation_requires_apply_callback():
    executor = RemediationExecutor()
    plan = executor.plan(
        _concept_drift_diagnosis(),
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=False,
    )

    result = executor.execute(
        plan,
        dry_run=False,
        verify_fn=lambda: [VerificationCheck(name="health", passed=True, detail="Passed")],
    )

    assert result.status == "blocked"
    assert result.verified is False


def test_mutation_requires_verification_callback():
    from unittest.mock import Mock

    executor = RemediationExecutor()
    plan = executor.plan(
        _concept_drift_diagnosis(),
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=False,
    )

    apply_fn = Mock(return_value=True)

    result = executor.execute(
        plan,
        dry_run=False,
        apply_fn=apply_fn,
    )

    assert result.status == "blocked"
    assert result.verified is False
    apply_fn.assert_not_called()


def test_empty_verification_cannot_report_success():
    executor = RemediationExecutor()
    plan = executor.plan(
        _concept_drift_diagnosis(),
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=False,
    )

    result = executor.execute(
        plan,
        dry_run=False,
        apply_fn=lambda: True,
        verify_fn=lambda: [],
    )

    assert result.status != "verified"
    assert result.verified is False


def test_dry_run_does_not_claim_verified_execution():
    from unittest.mock import Mock

    executor = RemediationExecutor()
    plan = executor.plan(_concept_drift_diagnosis())
    apply_fn = Mock(return_value=True)

    result = executor.execute(
        plan,
        dry_run=True,
        apply_fn=apply_fn,
    )

    assert result.status == "dry_run_passed"
    assert result.verified is False
    apply_fn.assert_not_called()


def test_unauthorized_execution_never_runs_precheck():
    from unittest.mock import Mock

    executor = RemediationExecutor()
    plan = executor.plan(_concept_drift_diagnosis())

    precheck_fn = Mock(return_value=[])
    apply_fn = Mock(return_value=True)

    result = executor.execute(
        plan,
        dry_run=False,
        precheck_fn=precheck_fn,
        apply_fn=apply_fn,
        verify_fn=lambda: [VerificationCheck(name="health", passed=True, detail="Passed")],
    )

    assert result.status == "blocked"
    precheck_fn.assert_not_called()
    apply_fn.assert_not_called()


def test_concurrent_approval_cannot_be_consumed_twice():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, Lock

    executor = RemediationExecutor(signing_key=_TEST_SIGNING_KEY)
    plan = executor.plan(_concept_drift_diagnosis())
    approval = _make_signed_approval()

    first_entered = Event()
    release_first = Event()
    counter_lock = Lock()
    applied_count = 0

    def first_precheck():
        first_entered.set()
        if not release_first.wait(timeout=10):
            raise RuntimeError("Timed out waiting for concurrent request")
        return []

    def apply():
        nonlocal applied_count
        with counter_lock:
            applied_count += 1
        return True

    def verify():
        return [
            VerificationCheck(
                name="health",
                passed=True,
                detail="Simulated verification passed",
            )
        ]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(
            executor.execute,
            plan,
            dry_run=False,
            approval=approval,
            precheck_fn=first_precheck,
            apply_fn=apply,
            verify_fn=verify,
        )

        try:
            assert first_entered.wait(timeout=10)

            second = pool.submit(
                executor.execute,
                plan,
                dry_run=False,
                approval=approval,
                apply_fn=apply,
                verify_fn=verify,
            )

            second_result = second.result(timeout=10)
        finally:
            release_first.set()

        first_result = first.result(timeout=10)

    statuses = sorted([first_result.status, second_result.status])

    assert applied_count == 1
    assert statuses == ["blocked", "verified"]


@pytest.mark.parametrize("stage", ["precheck", "apply", "verify", "rollback"])
def test_remediation_callback_exceptions_fail_closed(stage):
    from unittest.mock import Mock

    executor = RemediationExecutor()
    plan = executor.plan(
        _concept_drift_diagnosis(),
        environment=ExecutionEnvironment.SANDBOX,
        affects_live_traffic=False,
    )

    precheck_fn = Mock(return_value=[])
    apply_fn = Mock(return_value=True)
    verify_fn = Mock(
        return_value=[
            VerificationCheck(
                name="health",
                passed=True,
                detail="Simulated verification passed",
            )
        ]
    )
    rollback_fn = Mock(return_value=True)

    callbacks = {
        "precheck": precheck_fn,
        "apply": apply_fn,
        "verify": verify_fn,
        "rollback": rollback_fn,
    }

    callbacks[stage].side_effect = RuntimeError("Simulated callback failure")

    if stage == "rollback":
        verify_fn.return_value = [
            VerificationCheck(
                name="health",
                passed=False,
                detail="Simulated verification failure",
            )
        ]

    result = executor.execute(
        plan,
        dry_run=False,
        precheck_fn=precheck_fn,
        apply_fn=apply_fn,
        verify_fn=verify_fn,
        rollback_fn=rollback_fn,
    )

    assert result.verified is False
    assert result.status != "verified"
    assert len(executor.audit_log) == 1

    if stage == "precheck":
        assert result.status == "blocked"
        apply_fn.assert_not_called()
        verify_fn.assert_not_called()
        rollback_fn.assert_not_called()

    if stage == "apply":
        verify_fn.assert_not_called()

    if stage == "rollback":
        assert result.rolled_back is False
        rollback_fn.assert_called_once()


def test_authorization_verifier_exception_blocks_execution():
    from unittest.mock import Mock

    verifier = Mock(side_effect=RuntimeError("Simulated authorization failure"))

    executor = RemediationExecutor(authorization_verifier=verifier)
    plan = executor.plan(_concept_drift_diagnosis())
    approval = _make_signed_approval()

    precheck = Mock(return_value=[])
    apply = Mock(return_value=True)
    verify = Mock(return_value=[])

    result = executor.execute(
        plan,
        dry_run=False,
        approval=approval,
        precheck_fn=precheck,
        apply_fn=apply,
        verify_fn=verify,
    )

    verifier.assert_called_once()
    assert result.status == "blocked"
    assert result.verified is False
    assert len(executor.audit_log) == 1

    precheck.assert_not_called()
    apply.assert_not_called()
    verify.assert_not_called()


def test_production_verification_exception_requires_rollback_approval():
    from unittest.mock import Mock

    executor = RemediationExecutor(signing_key=_TEST_SIGNING_KEY)
    plan = executor.plan(_concept_drift_diagnosis())
    approval = _make_signed_approval()

    rollback = Mock(return_value=True)

    result = executor.execute(
        plan,
        dry_run=False,
        approval=approval,
        apply_fn=lambda: True,
        verify_fn=Mock(side_effect=RuntimeError("Simulated verification failure")),
        rollback_fn=rollback,
    )

    assert result.status == "verification_failed_rollback_required"
    assert result.verified is False
    assert result.rolled_back is False
    assert result.rollback_approval_required is True
    assert result.rollback_plan is not None
    assert result.rollback_plan.requires_approval is True
    assert len(executor.audit_log) == 1

    rollback.assert_not_called()


def test_failed_execution_does_not_release_consumed_approval():
    from unittest.mock import Mock

    executor = RemediationExecutor(signing_key=_TEST_SIGNING_KEY)
    plan = executor.plan(_concept_drift_diagnosis())
    approval = _make_signed_approval()

    verify = Mock(
        return_value=[
            VerificationCheck(
                name="health",
                passed=True,
                detail="Simulated verification passed",
            )
        ]
    )

    first = executor.execute(
        plan,
        dry_run=False,
        approval=approval,
        apply_fn=Mock(side_effect=RuntimeError("Simulated apply failure")),
        verify_fn=verify,
    )

    assert first.status == "failed"
    assert first.verified is False

    second_apply = Mock(return_value=True)

    second = executor.execute(
        plan,
        dry_run=False,
        approval=approval,
        apply_fn=second_apply,
        verify_fn=verify,
    )

    assert second.status == "blocked"
    assert second.verified is False
    assert len(executor.audit_log) == 2

    second_apply.assert_not_called()
    verify.assert_not_called()
