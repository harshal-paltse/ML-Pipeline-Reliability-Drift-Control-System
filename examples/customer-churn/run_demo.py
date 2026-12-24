"""Train a synthetic churn model and verify published Sydrel SDK/CLI behavior."""

import argparse
import hashlib
import json
import math
import subprocess
import sys

from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

import numpy as np
import pandas as pd
import sydrel

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from sydrel import GateStatus, Monitor, ReliabilityPolicy

if not __debug__:
    raise RuntimeError("Run without -O so demo assertions are enabled.")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--installation-report", type=Path, required=True,
    help="pip install --report JSON for the verified official wheel",
)
parser.add_argument(
    "--output-dir", type=Path, required=True,
    help="new directory for generated CSVs, JSON reports and command logs",
)
args = parser.parse_args()
ROOT = args.output_dir.resolve()
INSTALLATION_REPORT = args.installation_report.resolve()

FEATURES = [
    "monthly_sessions",
    "support_requests",
    "tenure_months",
]

MODEL_NAME = "synthetic-customer-churn"
MODEL_VERSION = "v1"

EXPECTED_WHEEL_HASH = (
    "36dc51a12eb3df98cfe9d20cbfec32dc4"
    "a34e0e428263c79b9d708a40578d2f8"
)


def write_json(filename, content):
    (ROOT / filename).write_text(
        json.dumps(content, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def verify_installation():
    assert version("sydrel") == "0.2.1"
    assert sydrel.__version__ == "0.2.1"

    assert Path(sydrel.__file__).resolve().is_relative_to(
        Path(sys.prefix).resolve()
    )

    installation = json.loads(
        INSTALLATION_REPORT.read_text(
            encoding="utf-8"
        )
    )

    entries = [
        item for item in installation["install"]
        if item["metadata"]["name"].lower() == "sydrel"
    ]

    assert len(entries) == 1

    download = entries[0]["download_info"]

    source = urlsplit(download["url"])
    if source.scheme == "file":
        wheel = Path(url2pathname(source.path))
        assert wheel.name == "sydrel-0.2.1-py3-none-any.whl"
        assert hashlib.sha256(wheel.read_bytes()).hexdigest() == EXPECTED_WHEEL_HASH
        print("Installation source: local copy of verified official wheel")
    else:
        assert (
            source.scheme == "https" and source.hostname == "files.pythonhosted.org"
        )
        print("Installation source: official PyPI file host")

    assert (
        download["archive_info"]["hashes"]["sha256"]
        == EXPECTED_WHEEL_HASH
    )

    print("Official Sydrel package: VERIFIED")
    print("Sydrel version:", version("sydrel"))
    print("scikit-learn version:", version("scikit-learn"))
    print("Installed SDK:", sydrel.__file__)


def generate_cohort(rows_per_class, seed):
    """
    Build reproducible, deliberately separable synthetic cohorts.

    Matched marginal distributions make this a controlled
    integration test, not a real-world accuracy benchmark.
    """

    rng = np.random.default_rng(seed)

    distributions = {
        0: {
            "monthly_sessions": (40.0, 60.0),
            "support_requests": (0.0, 3.0),
            "tenure_months": (24.0, 48.0),
        },
        1: {
            "monthly_sessions": (4.0, 12.0),
            "support_requests": (8.0, 18.0),
            "tenure_months": (2.0, 12.0),
        },
    }

    cohorts = []

    for label, ranges in distributions.items():
        data = {}

        for feature, bounds in ranges.items():
            values = np.linspace(
                bounds[0], bounds[1], rows_per_class
            ).round(4)

            data[feature] = rng.permutation(values)

        data["actual"] = np.full(
            rows_per_class, label, dtype=int
        )

        cohorts.append(pd.DataFrame(data))

    result = pd.concat(cohorts, ignore_index=True)

    order = rng.permutation(len(result))

    return result.iloc[order].reset_index(drop=True)


def prediction_batch(model, features, labels):
    probabilities = model.predict_proba(features)

    predictions = model.predict(features)

    confidence = probabilities.max(axis=1)

    batch = features.copy()

    batch["prediction"] = predictions.astype(int)
    batch["actual"] = np.asarray(labels, dtype=int)
    batch["confidence"] = confidence

    return batch


def run_cli(name, arguments, expected_exit=0):
    """
    Invoke the installed module independently of PowerShell's
    Windows executable argument handling.
    """

    command = [
        sys.executable,
        "-I",
        "-B",
        "-m",
        "sydrel.cli",
        *arguments,
    ]

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    (ROOT / f"{name}.log").write_text(
        result.stdout + "\n" + result.stderr,
        encoding="utf-8",
    )

    print(f"{name}: exit code {result.returncode}")

    if result.returncode != expected_exit:
        print(ascii(result.stdout[-2000:]))
        print(ascii(result.stderr[-2000:]))

        raise RuntimeError(
            f"{name}: expected exit {expected_exit}, "
            f"received {result.returncode}"
        )

    return result


def business_summary(payload):
    report = payload["report"]
    gate = payload["gate"]
    diagnosis = payload["diagnosis"]
    plan = payload["remediation_plan"]

    primary = diagnosis.get("primary_cause") or {}

    return {
        "health_score": report["health_score"],
        "gate_status": gate["status"],
        "exit_code": gate["exit_code"],
        "accuracy": report["performance"]["metrics"]["accuracy"],
        "average_confidence": report["performance"][
            "confidence_metrics"
        ]["avg_confidence"],
        "drift_score": report["drift"]["drift_score"],
        "drifted_features": report["drift"]["drifted_features"],
        "quality_failure_score": report["quality"]["failure_score"],
        "is_incident": diagnosis["is_incident"],
        "primary_cause": primary.get("category"),
        "recommended_action": plan["recommended_action"],
        "requires_approval": plan["requires_approval"],
        "blocking_rules": [
            item["rule_id"]
            for item in gate["evaluations"]
            if not item["passed"] and item["action"] == "fail"
        ],
    }


verify_installation()
# Never overwrite a previous run or tracked source files.
ROOT.mkdir(parents=True, exist_ok=False)

print("\n=== GENERATE INDEPENDENT SYNTHETIC COHORTS ===")

training = generate_cohort(1200, seed=101)
reference = generate_cohort(600, seed=202)
healthy = generate_cohort(600, seed=303)

training.to_csv(ROOT / "training.csv", index=False)

reference[FEATURES].to_csv(
    ROOT / "reference.csv",
    index=False,
)

print("Training records:", len(training))
print("Reference records:", len(reference))
print("Healthy test records:", len(healthy))

print("\n=== TRAIN SCIKIT-LEARN CLASSIFIER ===")

model = make_pipeline(
    StandardScaler(),
    LogisticRegression(
        C=10.0,
        max_iter=1000,
        random_state=42,
    ),
)

model.fit(
    training[FEATURES],
    training["actual"],
)

assert list(model.classes_) == [0, 1]

healthy_batch = prediction_batch(
    model,
    healthy[FEATURES],
    healthy["actual"],
)

# Simulate corrupted input features while retaining
# the original known labels for the evaluation records.

degraded_features = healthy[FEATURES].copy()

degraded_features["monthly_sessions"] += 100
degraded_features["support_requests"] -= 30
degraded_features["tenure_months"] += 100

degraded_batch = prediction_batch(
    model,
    degraded_features,
    healthy["actual"],
)

healthy_batch.to_csv(ROOT / "healthy.csv", index=False)
degraded_batch.to_csv(ROOT / "degraded.csv", index=False)

metrics = {}

for name, batch in (
    ("healthy", healthy_batch),
    ("degraded", degraded_batch),
):
    accuracy = float(
        accuracy_score(
            batch["actual"],
            batch["prediction"],
        )
    )

    confidence = float(batch["confidence"].mean())

    assert batch["confidence"].between(0.0, 1.0).all()

    metrics[name] = {
        "records": len(batch),
        "accuracy": accuracy,
        "average_confidence": confidence,
    }

    print(f"{name} accuracy: {accuracy:.4f}")
    print(f"{name} average confidence: {confidence:.4f}")

write_json("model-metrics.json", metrics)

assert metrics["healthy"]["accuracy"] >= 0.90
assert metrics["degraded"]["accuracy"] < 0.90

print("\n=== GENERATE DECLARATIVE RELIABILITY POLICY ===")

# Enforce a 90% accuracy floor for the demonstration.
# Baseline-delta and calibration thresholds are disabled
# because this CLI scenario does not provide that evidence.

policy = ReliabilityPolicy(
    name="customer-churn-demo-policy",
    model_name=MODEL_NAME,
    performance={
        "min_accuracy_fail": 0.90,
        "max_accuracy_drop_fail": None,
        "max_ece_warn": None,
    },
)

(ROOT / "sydrel.yaml").write_text(
    policy.to_yaml(),
    encoding="utf-8",
)

print("Reliability policy:", policy.name)
print("Minimum required accuracy: 90%")

print("\n=== VALIDATE PUBLIC CLI AND REFERENCE PROFILE ===")

cli_version = run_cli("cli-version", ["version"])

assert cli_version.stdout.strip() == "sydrel 0.2.1"

run_cli(
    "policy-validation",
    ["policy-validate", "sydrel.yaml"],
)

run_cli(
    "reference-profile",
    [
        "profile",
        "reference.csv",
        "--model-name", MODEL_NAME,
        "--model-version", MODEL_VERSION,
        "--out", "reference_profile.json",
    ],
)

assert (ROOT / "reference_profile.json").is_file()

print("\n=== RUN SDK AND CLI RELIABILITY CHECKS ===")

monitor = Monitor.from_files(
    str(ROOT / "reference_profile.json"),
    policy_path=str(ROOT / "sydrel.yaml"),
)

results = {}

for name, expected_status, expected_exit in (
    ("healthy", GateStatus.PASS, 0),
    ("degraded", GateStatus.FAIL, 1),
):
    print(f"\n--- {name.upper()} BATCH ---")

    # Both interfaces read the same serialized dataset.
    batch = pd.read_csv(ROOT / f"{name}.csv")

    bundle = monitor.check(
        batch[FEATURES],
        y_pred=batch["prediction"].tolist(),
        y_true=batch["actual"].tolist(),
        confidences=batch["confidence"].tolist(),
    )

    sdk_payload = {
        "report": bundle.report.model_dump(mode="json"),
        "gate": bundle.gate.model_dump(mode="json"),
        "diagnosis": bundle.diagnosis.model_dump(mode="json"),
        "remediation_plan": bundle.remediation_plan.model_dump(
            mode="json"
        ),
    }

    write_json(
        f"{name}-sdk-report.json",
        sdk_payload,
    )

    sdk_summary = business_summary(sdk_payload)

    print(json.dumps(sdk_summary, indent=2))

    assert bundle.gate.status == expected_status
    assert bundle.gate.exit_code == expected_exit

    run_cli(
        f"{name}-cli",
        [
            "check",
            f"{name}.csv",
            "--reference", "reference_profile.json",
            "--policy", "sydrel.yaml",
            "--pred-col", "prediction",
            "--target-col", "actual",
            "--conf-col", "confidence",
            "--format", "json",
            "--out-file", f"{name}-cli-report.json",
        ],
        expected_exit=expected_exit,
    )

    cli_payload = json.loads(
        (ROOT / f"{name}-cli-report.json").read_text(
            encoding="utf-8"
        )
    )

    cli_summary = business_summary(cli_payload)

    for field, sdk_value in sdk_summary.items():
        cli_value = cli_summary[field]

        if isinstance(sdk_value, float):
            assert math.isclose(
                sdk_value,
                cli_value,
                rel_tol=1e-6,
                abs_tol=1e-6,
            ), f"{name}: SDK/CLI mismatch in {field}"

        else:
            assert sdk_value == cli_value, (
                f"{name}: SDK/CLI mismatch in {field}"
            )

    assert math.isclose(
        sdk_summary["accuracy"],
        metrics[name]["accuracy"],
        abs_tol=0.001,
    )

    assert math.isclose(
        sdk_summary["average_confidence"],
        metrics[name]["average_confidence"],
        abs_tol=0.001,
    )

    if name == "healthy":
        assert not sdk_summary["is_incident"]
        assert sdk_summary["recommended_action"] == "notify_only"

    else:
        assert sdk_summary["is_incident"]
        assert sdk_summary["requires_approval"]
        assert sdk_summary["recommended_action"] != "notify_only"
        assert sdk_summary["drift_score"] > 0
        assert sdk_summary["blocking_rules"]

        diagnosis = sdk_payload["diagnosis"]

        # Require the specific mixed-signal scenario demonstrated in v0.2.1,
        # rather than silently skipping the quarantine assertion.
        assert sdk_summary["primary_cause"] == "covariate_shift"
        assert any(
            hypothesis.get("category") == "upstream_data_corruption"
            and bool(hypothesis.get("evidence"))
            for hypothesis in diagnosis.get("hypotheses", [])
        )
        assert sdk_summary["recommended_action"] == "quarantine_batch"
        assert {
            "drift.max_score_fail",
            "drift.max_psi_fail",
            "performance.min_accuracy",
        }.issubset(sdk_summary["blocking_rules"])

        print("Integrity-aware quarantine recommendation verified.")

        cli_diagnosis = run_cli(
            "degraded-diagnose",
            [
                "diagnose",
                "degraded.csv",
                "--reference", "reference_profile.json",
                "--policy", "sydrel.yaml",
                "--pred-col", "prediction",
                "--target-col", "actual",
                "--conf-col", "confidence",
                "--format", "json",
            ],
        )
        diagnostic_payload = json.loads(cli_diagnosis.stdout)
        for field in ("primary_cause", "hypotheses", "health_score", "is_incident"):
            assert diagnostic_payload[field] == diagnosis[field], field
        write_json("degraded-diagnose.json", diagnostic_payload)
        print("Standalone CLI diagnosis matches SDK")

    results[name] = sdk_summary

    print(f"{name}: SDK AND CLI RESULTS MATCH")

summary = {
    "demo": "synthetic-customer-churn",
    "sydrel_version": version("sydrel"),
    "scikit_learn_version": version("scikit-learn"),
    "training_records": len(training),
    "reference_records": len(reference),
    "model_metrics": metrics,
    "reliability_results": results,
    "verification": "passed",
    "release_wheel_sha256": EXPECTED_WHEEL_HASH,
    "remediation_executed": False,
    "limitations": (
        "Controlled synthetic demonstration; not an "
        "independent real-world model performance benchmark."
    ),
}

write_json("integration-summary.json", summary)

print("\n=== EXTERNAL ML INTEGRATION VERIFIED ===")
print("Healthy pipeline: PASS")
print("Degraded pipeline: FAIL")
print("SDK and CLI compatibility: PASS")
print("Model metrics and structured reports: VERIFIED")
print("Remediation recommendations: VERIFIED")
print("No remediation action was executed.")
