"""Verification tests for CI workflow hardening and external-repo reliability gate execution."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
ACTION_PATH = REPO_ROOT / ".github" / "actions" / "sydrel-gate" / "action.yml"
CI_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
SHA_USES_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")


def _extract_uses_values(steps: list[dict]) -> list[str]:
    return [str(step["uses"]) for step in steps if "uses" in step]


def test_sydrel_gate_action_security_and_external_install_contract():
    doc = yaml.safe_load(ACTION_PATH.read_text(encoding="utf-8"))
    steps = doc["runs"]["steps"]

    # Third-party actions must be pinned to 40-char commit SHAs.
    for uses in _extract_uses_values(steps):
        assert SHA_USES_RE.match(uses), f"Action step uses non-SHA-pinned ref: {uses}"

    # Must not blindly run `pip install ".[cli]"` from caller's repository directory.
    raw_action = ACTION_PATH.read_text(encoding="utf-8")
    assert 'pip install ".[cli]"' not in raw_action
    assert "action-checkout" in doc["inputs"]["install-source"]["default"]
    assert "sydrel-version" in doc["inputs"]
    assert "wheel-sha256" in doc["inputs"]

    # Inputs must flow through env:, never raw `${{ inputs.* }}` inside bash `run:`.
    for step in steps:
        run_script = step.get("run", "")
        assert "${{ inputs." not in run_script, (
            f"Unescaped inputs in run script of step {step.get('name')}"
        )
        assert "${{ github." not in run_script, (
            f"Unescaped github ctx in run script of step {step.get('name')}"
        )

    # Artifact upload step must run even when gate fails (`if: always()`).
    upload_steps = [
        s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    assert len(upload_steps) == 1
    assert "always()" in str(upload_steps[0].get("if", ""))


def test_ci_workflow_least_privilege_sha_pinning_and_required_jobs():
    doc = yaml.safe_load(CI_PATH.read_text(encoding="utf-8"))

    # Least-privilege root and job permissions.
    assert doc.get("permissions") == {}
    jobs = doc["jobs"]
    expected_jobs = {
        "core-lint",
        "core-test",
        "gate-verification",
        "frontend-build",
        "security-scan",
        "evidently-compatibility",
        "deploy-gate-check",
    }
    assert expected_jobs.issubset(jobs.keys())

    for job_name, job in jobs.items():
        assert job.get("permissions") == {"contents": "read"}, (
            f"Overly broad permissions in {job_name}"
        )
        for step in job.get("steps", []):
            uses = step.get("uses", "")
            if uses and not str(uses).startswith("./"):
                assert SHA_USES_RE.match(str(uses)), (
                    f"Unpinned third-party action in {job_name}: {uses}"
                )
            run_script = step.get("run", "")
            assert "${{ inputs." not in run_script
            assert "${{ steps." not in run_script

    # Ensure deployment gate depends on lint, tests, gate verification, frontend, and security scan.
    deploy_needs = set(jobs["deploy-gate-check"]["needs"])
    assert {
        "core-lint",
        "core-test",
        "gate-verification",
        "frontend-build",
        "security-scan",
        "evidently-compatibility",
    } == deploy_needs

    lint_cmds = "\n".join(s.get("run", "") for s in jobs["core-lint"]["steps"])
    assert "ruff check" in lint_cmds
    assert "ruff format --check" in lint_cmds
    assert "mypy src/" in lint_cmds

    fe_cmds = "\n".join(s.get("run", "") for s in jobs["frontend-build"]["steps"])
    assert "npm ci" in fe_cmds
    assert "npm run build" in fe_cmds
    assert "npm test" in fe_cmds


def test_external_repo_reliability_gate_pass_and_fail_block_deploy(tmp_path: Path):
    """Simulate external repository (without Sydrel pyproject.toml) running pass & fail CLI gates."""
    external_repo = tmp_path / "external_ml_service"
    external_repo.mkdir()
    assert not (external_repo / "pyproject.toml").exists()

    ref_df = pd.DataFrame(
        {
            "f1": [float(i % 20) for i in range(200)],
            "f2": [10.0 + float(i % 10) for i in range(200)],
        }
    )
    pass_df = pd.DataFrame(
        {
            "f1": [float(i % 20) for i in range(120)],
            "f2": [10.0 + float(i % 10) for i in range(120)],
            "prediction": [1] * 120,
            "target": [1] * 116 + [0] * 4,
            "confidence": [0.92] * 120,
        }
    )
    fail_df = pd.DataFrame(
        {
            "f1": [np.nan] * 80 + [50.0] * 40,
            "f2": [99.0] * 120,
            "prediction": [1] * 120,
            "target": [0] * 120,
            "confidence": [0.30] * 120,
        }
    )

    ref_path = external_repo / "ref.csv"
    pass_path = external_repo / "pass.csv"
    fail_path = external_repo / "fail.csv"
    policy_path = external_repo / "sydrel.yaml"
    ref_df.to_csv(ref_path, index=False)
    pass_df.to_csv(pass_path, index=False)
    fail_df.to_csv(fail_path, index=False)

    assert (
        subprocess.run(
            [sys.executable, "-m", "sydrel.cli", "init", "--out", str(policy_path)],
            cwd=external_repo,
            check=True,
            capture_output=True,
            text=True,
        ).returncode
        == 0
    )

    pass_report = external_repo / "reports" / "pass.md"
    pass_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "sydrel.cli",
            "check",
            str(pass_path),
            "--reference",
            str(ref_path),
            "--policy",
            str(policy_path),
            "--pred-col",
            "prediction",
            "--target-col",
            "target",
            "--conf-col",
            "confidence",
            "--format",
            "markdown",
            "--out-file",
            str(pass_report),
        ],
        cwd=external_repo,
        capture_output=True,
        text=True,
    )
    assert pass_proc.returncode == 0, pass_proc.stderr
    assert pass_report.is_file()
    assert "**PASS**" in pass_report.read_text(encoding="utf-8")

    # Failing batch must return exit code 1 so CI blocks downstream deployment.
    fail_json = external_repo / "reports" / "fail.json"
    fail_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "sydrel.cli",
            "check",
            str(fail_path),
            "--reference",
            str(ref_path),
            "--policy",
            str(policy_path),
            "--pred-col",
            "prediction",
            "--target-col",
            "target",
            "--conf-col",
            "confidence",
            "--format",
            "json",
            "--out-file",
            str(fail_json),
        ],
        cwd=external_repo,
        capture_output=True,
        text=True,
    )
    assert fail_proc.returncode == 1
    assert fail_json.is_file()
    parsed = json.loads(fail_json.read_text(encoding="utf-8"))
    assert parsed["gate"]["status"] == "fail"
    assert parsed["gate"]["passed"] is False
    assert parsed["gate"]["exit_code"] == 1


def test_evidently_compatibility_ci_contract():
    """Keep optional runtime verification mandatory in compatibility CI."""
    doc = yaml.safe_load(CI_PATH.read_text(encoding="utf-8"))
    jobs = doc["jobs"]

    job = jobs["evidently-compatibility"]

    assert job["runs-on"] == "ubuntu-latest"
    assert job["permissions"] == {"contents": "read"}
    assert job["needs"] == "core-lint"
    assert job["strategy"]["fail-fast"] is False
    assert job["strategy"]["matrix"]["python-version"] == ["3.11", "3.12"]

    assert "if" not in job
    assert not job.get("continue-on-error", False)

    steps = job["steps"]

    for step in steps:
        assert not step.get("continue-on-error", False)
        assert "if" not in step

    commands = "\n".join(step.get("run", "") for step in steps)

    assert '".[all,dev,evidently]"' in commands
    assert "python -m pip check" in commands
    assert "python -m pip_audit" in commands
    assert "backend/tests/test_monitoring.py" in commands
    assert "|| true" not in commands
    assert "|| echo" not in commands

    runtime_steps = [
        step for step in steps if "tests/test_evidently_adapter.py" in step.get("run", "")
    ]

    assert len(runtime_steps) == 1

    runtime_step = runtime_steps[0]

    assert runtime_step["env"]["SYDREL_REQUIRE_EVIDENTLY"] == "1"
    assert "assert is_evidently_available()" in runtime_step["run"]
    assert "0.7.23" in runtime_step["run"]
    assert "2.3.3" in runtime_step["run"]

    core_commands = "\n".join(step.get("run", "") for step in jobs["core-test"]["steps"])

    assert "tests/test_evidently_adapter.py" in core_commands
    assert '".[cli,server,safe-models,dev]"' in core_commands

    assert "evidently-compatibility" in jobs["deploy-gate-check"]["needs"]
