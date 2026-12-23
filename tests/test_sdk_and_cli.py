"""Tests for the Sydrel Python SDK and Typer/Rich CLI."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from sydrel import GateStatus, Monitor, ReliabilityPolicy
from sydrel.cli.app import app

runner = CliRunner()


def _write_sample_csvs(tmp_path: Path) -> tuple[Path, Path]:
    rng = np.random.default_rng(100)
    ref_df = pd.DataFrame({"x1": rng.normal(0, 1, 250), "x2": rng.normal(50, 5, 250)})
    cur_df = pd.DataFrame(
        {
            "x1": rng.normal(0, 1, 120),
            "x2": rng.normal(50, 5, 120),
            "pred": [1] * 120,
            "target": [1] * 115 + [0] * 5,
            "conf": [0.91] * 120,
        }
    )
    ref_path = tmp_path / "ref.csv"
    cur_path = tmp_path / "cur.csv"
    ref_df.to_csv(ref_path, index=False)
    cur_df.to_csv(cur_path, index=False)
    return ref_path, cur_path


@pytest.mark.parametrize(
    ("strict", "expected_status", "expected_exit"),
    [
        (False, GateStatus.WARN, 0),
        (True, GateStatus.FAIL, 1),
    ],
)
def test_sdk_monitor_from_files_and_check(
    tmp_path: Path,
    strict: bool,
    expected_status: GateStatus,
    expected_exit: int,
):
    ref_path, cur_path = _write_sample_csvs(tmp_path)
    monitor = Monitor.from_files(ref_path, model_name="demo", model_version="v1")
    prof_path = monitor.save_reference(tmp_path / "ref_profile.json")
    assert prof_path.exists()

    monitor_from_prof = Monitor.from_files(prof_path)
    cur_df = pd.read_csv(cur_path)
    bundle = monitor_from_prof.check(
        cur_df,
        y_pred=cur_df["pred"].tolist(),
        y_true=cur_df["target"].tolist(),
        confidences=cur_df["conf"].tolist(),
        strict_warnings=strict,
    )

    # The original sample exceeds the configured PSI warning limit.
    assert bundle.gate.status == expected_status
    assert bundle.gate.passed is (expected_exit == 0)
    assert bundle.gate.exit_code == expected_exit
    assert bundle.gate.failures == []
    assert len(bundle.gate.warnings) == 1

    psi_rule = next(
        rule for rule in bundle.gate.evaluations if rule.rule_id == "drift.max_psi_warn"
    )

    assert psi_rule.passed is False
    assert psi_rule.metric == "drift.max_psi"
    assert psi_rule.action == "warn"
    assert psi_rule.operator == "lte"
    assert psi_rule.threshold == 0.15
    assert psi_rule.actual_value is not None
    assert 0.15 < psi_rule.actual_value <= 0.30
    assert psi_rule.actual_value == max(feature.psi for feature in bundle.report.drift.features)
    assert bundle.gate.warnings == [psi_rule.message]
    assert bundle.report.health_score >= 80.0


def test_sdk_monitor_healthy_identical_distributions(tmp_path: Path):
    """Identical feature distributions must pass the default policy."""
    ref_path, _ = _write_sample_csvs(tmp_path)

    monitor = Monitor.from_files(
        ref_path,
        model_name="healthy-demo",
        model_version="v1",
    )

    profile_path = monitor.save_reference(tmp_path / "healthy_profile.json")
    assert profile_path.exists()

    restored = Monitor.from_files(profile_path)
    current = pd.read_csv(ref_path)

    bundle = restored.check(
        current,
        y_pred=[1] * len(current),
        y_true=[1] * len(current),
        confidences=[0.95] * len(current),
        strict_warnings=True,
    )

    assert bundle.gate.status == GateStatus.PASS
    assert bundle.gate.passed is True
    assert bundle.gate.exit_code == 0
    assert bundle.gate.failures == []
    assert bundle.gate.warnings == []
    assert bundle.report.health_score >= 80.0
    assert bundle.report.quality.schema_valid is True
    assert bundle.report.drift.drift_score == 0.0

    psi_rule = next(
        rule for rule in bundle.gate.evaluations if rule.rule_id == "drift.max_psi_warn"
    )

    assert psi_rule.passed is True
    assert psi_rule.actual_value == pytest.approx(0.0)
    assert psi_rule.threshold == 0.15


def test_cli_init_profile_check_and_diagnose(tmp_path: Path):
    ref_path, cur_path = _write_sample_csvs(tmp_path)
    pol_path = tmp_path / "sydrel.yaml"
    prof_path = tmp_path / "ref.json"

    res_init = runner.invoke(app, ["init", "--out", str(pol_path)])
    assert res_init.exit_code == 0
    assert ReliabilityPolicy.from_yaml(pol_path).name == "default-reliability-policy"

    res_val = runner.invoke(app, ["policy-validate", str(pol_path)])
    assert res_val.exit_code == 0

    res_prof = runner.invoke(app, ["profile", str(ref_path), "--out", str(prof_path)])
    assert res_prof.exit_code == 0
    assert prof_path.exists()

    res_check = runner.invoke(
        app,
        [
            "check",
            str(cur_path),
            "--reference",
            str(prof_path),
            "--policy",
            str(pol_path),
            "--pred-col",
            "pred",
            "--target-col",
            "target",
            "--conf-col",
            "conf",
            "--format",
            "json",
        ],
    )
    assert res_check.exit_code == 0
    assert '"health_score"' in res_check.stdout

    # Inject severe drift and verify gate returns non-zero exit code
    rng = np.random.default_rng(77)
    bad_df = pd.DataFrame({"x1": rng.normal(8.0, 1.0, 120), "x2": rng.normal(120, 5, 120)})
    bad_path = tmp_path / "bad.csv"
    bad_df.to_csv(bad_path, index=False)

    res_fail = runner.invoke(
        app,
        ["check", str(bad_path), "--reference", str(prof_path), "--policy", str(pol_path)],
    )
    assert res_fail.exit_code == 1

    res_diag = runner.invoke(
        app,
        ["diagnose", str(bad_path), "--reference", str(prof_path), "--format", "json"],
    )
    assert res_diag.exit_code == 0
    assert "covariate_shift" in res_diag.stdout
