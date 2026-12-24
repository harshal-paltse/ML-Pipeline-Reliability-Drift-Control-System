"""Safe, human-authorized remediation planner/executor and secure model artifact loader."""

from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Callable

from sydrel.core.types import utc_now
from sydrel.diagnosis.models import IncidentDiagnosis, RootCauseCategory
from sydrel.policy.engine import GateDecision
from sydrel.remediation.models import (
    ExecutionEnvironment,
    RemediationActionType,
    RemediationApproval,
    RemediationAuditRecord,
    RemediationPlan,
    RemediationResult,
    VerificationCheck,
)

logger = logging.getLogger(__name__)

_MIN_SIGNING_KEY_LEN = 32


class UnsafeArtifactError(RuntimeError):
    """Raised when attempting to deserialize an untrusted or unsafe model format."""


def compute_sha256(path: str | Path) -> str:
    """Compute SHA-256 hex digest of a file using chunked reads."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sign_approval(approval: RemediationApproval, signing_key: str) -> RemediationApproval:
    """Sign a RemediationApproval using HMAC-SHA256 over its canonical fields."""
    if len(signing_key) < _MIN_SIGNING_KEY_LEN:
        raise ValueError(f"signing_key must be at least {_MIN_SIGNING_KEY_LEN} characters.")
    sig = hmac.new(
        signing_key.encode("utf-8"),
        approval.canonical_payload().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return approval.model_copy(update={"signature": sig})


def verify_approval_signature(approval: RemediationApproval, signing_key: str) -> bool:
    """Verify HMAC-SHA256 signature of a RemediationApproval in constant time."""
    if not approval.signature or len(signing_key) < _MIN_SIGNING_KEY_LEN:
        return False
    expected = hmac.new(
        signing_key.encode("utf-8"),
        approval.canonical_payload().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, approval.signature)


class SafeArtifactLoader:
    """
    Loads model artifacts safely by default.

    Pickle/joblib artifacts require explicit opt-in and a SHA-256
    checksum obtained from a trusted source.
    """

    SAFE_EXTENSIONS = {".skops", ".json"}
    UNSAFE_PICKLE_EXTENSIONS = {".pkl", ".pickle", ".joblib"}

    def load(
        self,
        path: str | Path,
        *,
        expected_sha256: str | None = None,
        allow_unsafe_pickle: bool = False,
    ) -> Any:
        import io
        import json
        import re

        p = Path(path)

        if not p.exists() or not p.is_file():
            raise FileNotFoundError(f"Artifact not found: {p}")

        ext = p.suffix.lower()

        if ext not in self.SAFE_EXTENSIONS | self.UNSAFE_PICKLE_EXTENSIONS:
            raise UnsafeArtifactError(f"Unsupported artifact extension '{ext}'.")

        if ext in self.UNSAFE_PICKLE_EXTENSIONS:
            if not allow_unsafe_pickle:
                raise UnsafeArtifactError(
                    f"Refusing to deserialize '{p.name}' ({ext}) "
                    "because pickle/joblib can execute arbitrary code. "
                    "Use .skops or prediction telemetry instead."
                )

            if expected_sha256 is None:
                raise UnsafeArtifactError(
                    "A trusted SHA-256 checksum is required for pickle/joblib artifacts."
                )

        if expected_sha256 is not None:
            if not isinstance(expected_sha256, str) or not re.fullmatch(
                r"[0-9a-fA-F]{64}", expected_sha256
            ):
                raise UnsafeArtifactError(
                    "Invalid SHA-256 checksum: expected 64 hexadecimal characters."
                )

        content = p.read_bytes()

        if expected_sha256 is not None:
            actual = hashlib.sha256(content).hexdigest()

            if not hmac.compare_digest(actual, expected_sha256.lower()):
                raise UnsafeArtifactError(f"SHA-256 checksum mismatch for {p.name}.")

        if ext in self.UNSAFE_PICKLE_EXTENSIONS:
            import joblib

            return joblib.load(io.BytesIO(content))

        if ext == ".skops":
            try:
                from skops import io as skops_io
            except ImportError as exc:
                raise ImportError(
                    "Install `sydrel[safe-models]` (skops) to load .skops files."
                ) from exc

            untrusted = skops_io.get_untrusted_types(data=content)

            if untrusted:
                raise UnsafeArtifactError(
                    f"Refusing to load .skops file containing untrusted types: {untrusted}"
                )

            return skops_io.loads(content, trusted=[])

        if ext == ".json":
            return json.loads(content.decode("utf-8"))

        raise UnsafeArtifactError(f"Unsupported artifact extension '{ext}'.")


def _resolve_effective_environment(
    environment: ExecutionEnvironment,
    affects_live_traffic: bool,
) -> tuple[ExecutionEnvironment, bool]:
    """
    Resolve effective governance environment.
    Any environment affecting live production traffic is treated as PRODUCTION.
    Only SANDBOX with affects_live_traffic=False is an isolated sandbox.
    """
    if environment == ExecutionEnvironment.PRODUCTION or affects_live_traffic:
        return ExecutionEnvironment.PRODUCTION, False
    if environment == ExecutionEnvironment.CANARY:
        return ExecutionEnvironment.CANARY, False
    return ExecutionEnvironment.SANDBOX, True


class RemediationExecutor:
    """
    Plans and executes remediations with strict environment separation,
    verifiable human authorization, dry-run support, audit logging, and
    isolated-sandbox-only automatic rollback.
    """

    def __init__(
        self,
        *,
        signing_key: str | None = None,
        authorization_verifier: Callable[[RemediationApproval, RemediationPlan], bool]
        | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if signing_key is not None and len(signing_key) < _MIN_SIGNING_KEY_LEN:
            raise ValueError(f"signing_key must be at least {_MIN_SIGNING_KEY_LEN} characters.")
        self._signing_key = signing_key
        self._authorization_verifier = authorization_verifier
        self._clock = clock or utc_now
        self._consumed_approvals: set[str] = set()
        self._approval_lock = Lock()
        self.audit_log: list[RemediationAuditRecord] = []

    @property
    def has_trusted_authorizer(self) -> bool:
        """Return True if a cryptographic or custom authorization verifier is configured."""
        return self._signing_key is not None or self._authorization_verifier is not None

    def plan(
        self,
        diagnosis: IncidentDiagnosis,
        gate: GateDecision | None = None,
        *,
        environment: ExecutionEnvironment = ExecutionEnvironment.PRODUCTION,
        affects_live_traffic: bool | None = None,
    ) -> RemediationPlan:
        live_traffic = (
            affects_live_traffic
            if affects_live_traffic is not None
            else environment != ExecutionEnvironment.SANDBOX
        )
        effective_env, is_isolated_sandbox = _resolve_effective_environment(
            environment, live_traffic
        )

        primary = diagnosis.primary_cause
        if (
            not diagnosis.is_incident
            or primary is None
            or primary.category == RootCauseCategory.NOMINAL
        ):
            return RemediationPlan(
                model_name=diagnosis.model_name,
                model_version=diagnosis.model_version,
                environment=effective_env,
                affects_live_traffic=live_traffic,
                incident_summary="No active reliability incident.",
                recommended_action=RemediationActionType.NOTIFY_ONLY,
                requires_approval=False,
                rationale="All checks nominal.",
            )

        cat = primary.category
        integrity_categories = (
            RootCauseCategory.SCHEMA_DRIFT,
            RootCauseCategory.UPSTREAM_DATA_CORRUPTION,
        )
        mixed_integrity_evidence = cat == RootCauseCategory.COVARIATE_SHIFT and any(
            hypothesis.category in integrity_categories and bool(hypothesis.evidence)
            for hypothesis in diagnosis.hypotheses
        )

        if cat in integrity_categories or mixed_integrity_evidence:
            return RemediationPlan(
                model_name=diagnosis.model_name,
                model_version=diagnosis.model_version,
                environment=effective_env,
                affects_live_traffic=live_traffic,
                incident_summary=diagnosis.narrative,
                recommended_action=RemediationActionType.QUARANTINE_BATCH,
                fallback_actions=[RemediationActionType.FALLBACK_BASELINE],
                requires_approval=not is_isolated_sandbox,
                preconditions=[
                    (
                        "Investigate suspected input integrity issues before using "
                        "affected records for retraining."
                        if mixed_integrity_evidence
                        else "Upstream schema/null anomalies must NOT be fed into retraining."
                    ),
                    "Quarantine sink or fallback route must be writable/reachable.",
                ],
                rationale=(
                    "Covariate shift is accompanied by possible data integrity issues; "
                    "quarantine affected records until the evidence is investigated."
                    if mixed_integrity_evidence
                    else "Prevent corrupted/malformed inputs from polluting model state or retraining datasets."
                ),
            )

        if cat == RootCauseCategory.CONCEPT_DRIFT:
            return RemediationPlan(
                model_name=diagnosis.model_name,
                model_version=diagnosis.model_version,
                environment=effective_env,
                affects_live_traffic=live_traffic,
                incident_summary=diagnosis.narrative,
                recommended_action=RemediationActionType.ROLLBACK_MODEL,
                fallback_actions=[RemediationActionType.TRIGGER_RETRAINING],
                requires_approval=not is_isolated_sandbox,
                preconditions=[
                    "Previous stable model candidate must pass health & schema verification on shadow data.",
                ],
                rationale="Supervised performance degraded against baseline; verify and restore stable baseline or retrain on recent labeled data.",
            )

        if cat == RootCauseCategory.COVARIATE_SHIFT:
            return RemediationPlan(
                model_name=diagnosis.model_name,
                model_version=diagnosis.model_version,
                environment=effective_env,
                affects_live_traffic=live_traffic,
                incident_summary=diagnosis.narrative,
                recommended_action=RemediationActionType.TRIGGER_RETRAINING,
                fallback_actions=[RemediationActionType.FALLBACK_BASELINE],
                requires_approval=not is_isolated_sandbox,
                preconditions=[
                    "Input batch schema must be valid (no upstream corruption).",
                    "Candidate retrained model must pass PolicyEngine gate before promotion.",
                ],
                rationale=(
                    "Covariate shift suspected; candidate retraining requires validated "
                    "inputs and shadow policy verification before cutover."
                ),
            )

        if cat == RootCauseCategory.CALIBRATION_DECAY:
            return RemediationPlan(
                model_name=diagnosis.model_name,
                model_version=diagnosis.model_version,
                environment=effective_env,
                affects_live_traffic=live_traffic,
                incident_summary=diagnosis.narrative,
                recommended_action=RemediationActionType.RECALIBRATE_PROBABILITIES,
                fallback_actions=[RemediationActionType.NOTIFY_ONLY],
                requires_approval=not is_isolated_sandbox,
                preconditions=["Recent labeled validation sample available for calibration fit."],
                rationale="Restore probability calibration without altering decision boundaries prematurely.",
            )

        action = (
            RemediationActionType.FALLBACK_BASELINE
            if (gate is not None and not gate.passed)
            else RemediationActionType.NOTIFY_ONLY
        )
        return RemediationPlan(
            model_name=diagnosis.model_name,
            model_version=diagnosis.model_version,
            environment=effective_env,
            affects_live_traffic=live_traffic,
            incident_summary=diagnosis.narrative,
            recommended_action=action,
            requires_approval=(action != RemediationActionType.NOTIFY_ONLY)
            and not is_isolated_sandbox,
            preconditions=["Verify target health improves post-action."],
            rationale=primary.summary,
        )

    def _validate_authorization(
        self,
        plan: RemediationPlan,
        effective_env: ExecutionEnvironment,
        approval: RemediationApproval | None,
        approved: bool,
    ) -> tuple[bool, str | None]:
        """Validate verifiable human authorization for production/canary mutations."""
        if not self.has_trusted_authorizer:
            return (
                False,
                "Trusted authorization mechanism is unavailable; live remediation execution is disabled "
                "(recommendations and dry-run remain available).",
            )

        if approval is None:
            if approved:
                return (
                    False,
                    f"Caller-supplied approved=True is insufficient for '{effective_env.value}'; "
                    "a verifiable RemediationApproval is required.",
                )
            return (
                False,
                f"Action '{plan.recommended_action.value}' in '{effective_env.value}' requires explicit human approval.",
            )

        if approval.approval_id in self._consumed_approvals:
            return False, f"Approval '{approval.approval_id}' has already been consumed."

        now = self._clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        if approval.approved_at.astimezone(timezone.utc) > now:
            return False, f"Approval '{approval.approval_id}' timestamp is in the future."
        if now >= approval.expires_at.astimezone(timezone.utc):
            return (
                False,
                f"Approval '{approval.approval_id}' expired at {approval.expires_at.isoformat()}.",
            )

        if approval.approved_action != plan.recommended_action:
            return (
                False,
                f"Approval '{approval.approval_id}' is scoped to '{approval.approved_action.value}', "
                f"not '{plan.recommended_action.value}'.",
            )

        if approval.environment != effective_env:
            return (
                False,
                f"Approval '{approval.approval_id}' is scoped to '{approval.environment.value}', "
                f"not '{effective_env.value}'.",
            )

        if approval.model_name != plan.model_name or approval.model_version != plan.model_version:
            return (
                False,
                f"Approval '{approval.approval_id}' targets '{approval.model_name}:{approval.model_version}', "
                f"not '{plan.model_name}:{plan.model_version}'.",
            )

        if self._signing_key is not None and not verify_approval_signature(
            approval, self._signing_key
        ):
            return (
                False,
                f"Approval '{approval.approval_id}' failed cryptographic signature verification.",
            )

        if self._authorization_verifier is not None and not self._authorization_verifier(
            approval, plan
        ):
            return False, f"Approval '{approval.approval_id}' rejected by authorization verifier."

        return True, None

    def _record_outcome(
        self,
        *,
        plan: RemediationPlan,
        effective_env: ExecutionEnvironment,
        live_traffic: bool,
        dry_run: bool,
        approval: RemediationApproval | None,
        status: str,
        preconditions_met: bool,
        verified: bool,
        rolled_back: bool = False,
        rollback_approval_required: bool = False,
        rollback_plan: RemediationPlan | None = None,
        checks: list[VerificationCheck] | None = None,
        message: str,
    ) -> RemediationResult:
        check_list = list(checks or [])
        record = RemediationAuditRecord(
            plan_id=plan.plan_id,
            action=plan.recommended_action,
            requested_environment=plan.environment,
            effective_environment=effective_env,
            affects_live_traffic=live_traffic,
            model_name=plan.model_name,
            model_version=plan.model_version,
            dry_run=dry_run,
            approval_id=approval.approval_id if approval else None,
            approver=approval.approver if approval else None,
            status=status,
            preconditions_met=preconditions_met,
            verified=verified,
            rolled_back=rolled_back,
            rollback_approval_required=rollback_approval_required,
            checks=check_list,
            message=message,
        )
        self.audit_log.append(record)
        logger.info(
            "remediation_decision plan_id=%s action=%s env=%s live_traffic=%s dry_run=%s status=%s approval_id=%s approver=%s",
            plan.plan_id,
            plan.recommended_action.value,
            effective_env.value,
            live_traffic,
            dry_run,
            status,
            record.approval_id,
            record.approver,
        )
        return RemediationResult(
            plan_id=plan.plan_id,
            action=plan.recommended_action,
            environment=plan.environment,
            effective_environment=effective_env,
            affects_live_traffic=live_traffic,
            status=status,
            dry_run=dry_run,
            preconditions_met=preconditions_met,
            verified=verified,
            rolled_back=rolled_back,
            rollback_approval_required=rollback_approval_required,
            rollback_plan=rollback_plan,
            approval_id=record.approval_id,
            approver=record.approver,
            checks=check_list,
            message=message,
        )

    def execute(
        self,
        plan: RemediationPlan,
        *,
        dry_run: bool = True,
        approval: RemediationApproval | None = None,
        approved: bool = False,
        environment: ExecutionEnvironment | None = None,
        affects_live_traffic: bool | None = None,
        precheck_fn: Callable[[], list[VerificationCheck]] | None = None,
        apply_fn: Callable[[], bool] | None = None,
        verify_fn: Callable[[], list[VerificationCheck]] | None = None,
        rollback_fn: Callable[[], bool] | None = None,
    ) -> RemediationResult:
        """
        Execute a RemediationPlan with environment separation and verifiable authorization:
          1. Resolve effective environment (any live-traffic target is treated as PRODUCTION).
          2. Run preconditions.
          3. In dry_run mode, stop without mutating state.
          4. For non-sandbox mutations, require a trusted authorizer and valid RemediationApproval.
          5. Run apply_fn and post-checks. On verification failure:
             - Isolated sandbox: allow automatic rollback_fn.
             - Canary/production: stop without automatic rollback and request rollback approval.
        """
        environment_rank = {
            ExecutionEnvironment.SANDBOX: 0,
            ExecutionEnvironment.CANARY: 1,
            ExecutionEnvironment.PRODUCTION: 2,
        }

        req_env = max(
            plan.environment,
            environment if environment is not None else plan.environment,
            key=lambda value: environment_rank[value],
        )
        live_traffic = (
            plan.affects_live_traffic
            or affects_live_traffic is True
            or req_env == ExecutionEnvironment.PRODUCTION
        )

        effective_env, is_isolated_sandbox = _resolve_effective_environment(req_env, live_traffic)

        def blocked(message: str) -> RemediationResult:
            return self._record_outcome(
                plan=plan,
                effective_env=effective_env,
                live_traffic=live_traffic,
                dry_run=dry_run,
                approval=approval,
                status="blocked",
                preconditions_met=False,
                verified=False,
                message=message,
            )

        if (
            environment is not None
            and environment_rank[environment] < environment_rank[plan.environment]
        ):
            return blocked("Remediation environment downgrade is prohibited.")

        if plan.affects_live_traffic and affects_live_traffic is False:
            return blocked("Live-traffic protection cannot be disabled.")

        is_mutating = plan.recommended_action != RemediationActionType.NOTIFY_ONLY

        if not dry_run and not is_mutating:
            return self._record_outcome(
                plan=plan,
                effective_env=effective_env,
                live_traffic=live_traffic,
                dry_run=False,
                approval=None,
                status="notification_only",
                preconditions_met=False,
                verified=False,
                message="Notification-only recommendation; no callbacks executed.",
            )

        if not dry_run and is_mutating:
            if not is_isolated_sandbox:
                with self._approval_lock:
                    try:
                        auth_ok, reason = self._validate_authorization(
                            plan, effective_env, approval, approved
                        )
                    except Exception:
                        return blocked("Authorization verification failed. Execution denied.")
                    if not auth_ok:
                        return blocked(reason or "Remediation authorization denied.")

                    if apply_fn is None or verify_fn is None:
                        return blocked("Mutation requires both apply_fn and verify_fn callbacks.")

                    assert approval is not None
                    self._consumed_approvals.add(approval.approval_id)

            elif apply_fn is None or verify_fn is None:
                return blocked("Mutation requires both apply_fn and verify_fn callbacks.")

        try:
            checks = list(precheck_fn()) if precheck_fn is not None else []
        except Exception:
            return blocked("Precheck callback failed. Execution blocked.")
        if not all(c.passed for c in checks):
            return self._record_outcome(
                plan=plan,
                effective_env=effective_env,
                live_traffic=live_traffic,
                dry_run=dry_run,
                approval=approval,
                status="blocked",
                preconditions_met=False,
                verified=False,
                checks=checks,
                message="Remediation blocked: one or more preconditions failed.",
            )

        if dry_run:
            return self._record_outcome(
                plan=plan,
                effective_env=effective_env,
                live_traffic=live_traffic,
                dry_run=True,
                approval=approval,
                status="dry_run_passed",
                preconditions_met=True,
                verified=False,
                checks=checks,
                message=f"Dry-run passed for action '{plan.recommended_action.value}' in '{effective_env.value}'. No state mutated.",
            )

        if apply_fn is not None:
            try:
                applied = apply_fn()
            except Exception:
                return self._record_outcome(
                    plan=plan,
                    effective_env=effective_env,
                    live_traffic=live_traffic,
                    dry_run=False,
                    approval=approval,
                    status="failed",
                    preconditions_met=True,
                    verified=False,
                    checks=checks,
                    message=(
                        "Apply callback failed. Mutation state is uncertain. "
                        "Manual investigation required."
                    ),
                )
            if not applied:
                return self._record_outcome(
                    plan=plan,
                    effective_env=effective_env,
                    live_traffic=live_traffic,
                    dry_run=False,
                    approval=approval,
                    status="failed",
                    preconditions_met=True,
                    verified=False,
                    checks=checks,
                    message=f"Execution of '{plan.recommended_action.value}' returned False.",
                )

        assert verify_fn is not None
        try:
            post_checks = list(verify_fn())
        except Exception:
            post_checks = [
                VerificationCheck(
                    name="verification_callback",
                    passed=False,
                    detail="Verification callback failed.",
                )
            ]
        all_checks = [*checks, *post_checks]
        verified = bool(post_checks) and all(c.passed for c in post_checks)

        if not verified:
            if is_isolated_sandbox:
                try:
                    rb_ok = rollback_fn() is True if rollback_fn is not None else False
                except Exception:
                    rb_ok = False
                    all_checks.append(
                        VerificationCheck(
                            name="rollback_callback",
                            passed=False,
                            detail="Rollback callback failed. State is uncertain.",
                        )
                    )
                return self._record_outcome(
                    plan=plan,
                    effective_env=effective_env,
                    live_traffic=live_traffic,
                    dry_run=False,
                    approval=approval,
                    status="rolled_back" if rb_ok else "failed",
                    preconditions_met=True,
                    verified=False,
                    rolled_back=rb_ok,
                    checks=all_checks,
                    message="Sandbox post-verification failed; isolated sandbox rollback executed."
                    if rb_ok
                    else "Sandbox post-verification failed and rollback did not succeed.",
                )

            rollback_plan = RemediationPlan(
                model_name=plan.model_name,
                model_version=plan.model_version,
                environment=effective_env,
                affects_live_traffic=True,
                incident_summary=f"Post-verification failed after '{plan.recommended_action.value}' (plan_id={plan.plan_id}).",
                recommended_action=RemediationActionType.ROLLBACK_MODEL,
                requires_approval=True,
                preconditions=[
                    "Confirm target baseline version and obtain explicit human rollback authorization."
                ],
                rationale=f"Verification checks failed in '{effective_env.value}'; automatic production rollback is prohibited.",
            )
            return self._record_outcome(
                plan=plan,
                effective_env=effective_env,
                live_traffic=live_traffic,
                dry_run=False,
                approval=approval,
                status="verification_failed_rollback_required",
                preconditions_met=True,
                verified=False,
                rolled_back=False,
                rollback_approval_required=True,
                rollback_plan=rollback_plan,
                checks=all_checks,
                message=(
                    f"Post-verification failed in '{effective_env.value}'. Execution stopped; "
                    "explicit human approval is required before executing rollback."
                ),
            )

        return self._record_outcome(
            plan=plan,
            effective_env=effective_env,
            live_traffic=live_traffic,
            dry_run=False,
            approval=approval,
            status="verified",
            preconditions_met=True,
            verified=True,
            checks=all_checks,
            message=f"Action '{plan.recommended_action.value}' executed and verified in '{effective_env.value}'.",
        )
