"""Tests for the Sydrel Python SDK and Typer/Rich CLI."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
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


def test_sdk_monitor_from_files_and_check(tmp_path: Path):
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
    )
    assert bundle.gate.status == GateStatus.PASS
    assert bundle.report.health_score >= 80.0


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
