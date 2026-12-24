<p align="center">
  <img src="https://raw.githubusercontent.com/harshal-paltse/sydrel/main/assets/sydrel-logo-transparent.png" alt="Sydrel" width="500">
</p>

<h3 align="center">The Reliability Layer for AI.</h3>

<p align="center">
  Open-source, telemetry-first reliability infrastructure for detecting,
  diagnosing, and gating machine learning pipeline failures.
</p>

<p align="center">
  <a href="https://github.com/harshal-paltse/sydrel/actions/workflows/ci.yml">
    <img src="https://github.com/harshal-paltse/sydrel/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI">
  </a>
  <a href="https://github.com/harshal-paltse/sydrel/blob/main/LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-0D7377" alt="MIT License">
  </a>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Version-0.2.1-blue" alt="Version">
  <img src="https://img.shields.io/badge/Status-Alpha-orange" alt="Alpha">
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React-20232A?logo=react" alt="React">
</p>

<p align="center">
  <a href="#overview">Overview</a> ·
  <a href="#start-here-evaluate-sydrel-alpha">Start Here</a> ·
  <a href="#verified-github-reliability-gate-demo">Gate Demo</a> ·
  <a href="#five-minute-quick-start">Quick Start</a> ·
  <a href="#python-sdk">Python SDK</a> ·
  <a href="#cli-reference">CLI</a> ·
  <a href="#cicd-integration">CI/CD</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#optional-server--dashboard">Dashboard</a> ·
  <a href="#security--governance">Security</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

---

## Overview

Machine learning pipelines can fail silently.

Changes in input data, broken schemas, missing values,
distribution shifts, declining model confidence, and
degrading predictive performance can reduce the reliability
of machine learning systems without immediately triggering
traditional infrastructure alerts.

**Sydrel** is an open-source, developer-first reliability
toolkit designed to help engineering teams detect,
understand, and prevent machine learning pipeline failures.

Sydrel combines data quality validation, statistical drift
detection, model performance evaluation, declarative
reliability policies, evidence-based incident diagnosis,
and CI/CD reliability gates into a unified engine.

Its core functionality operates independently of web servers,
databases, dashboards, and cloud infrastructure.

> **Release Status — v0.2.1 Alpha**
>
> Sydrel is currently undergoing active stabilization.
> Sydrel is an Alpha project intended for evaluation.
> Published Alpha packages are available on [PyPI](https://pypi.org/project/sydrel/).
> See [GitHub releases](https://github.com/harshal-paltse/sydrel/releases) for version-specific release notes.
> Install from PyPI for evaluation, or from source for development.
> Production readiness, distributed execution, and
> enterprise-scale operation have not been fully validated.

---

## Start Here: Evaluate Sydrel Alpha

New to Sydrel? Use a fresh Python environment and synthetic data.

1. [Run the pinned PyPI quick start](https://github.com/harshal-paltse/sydrel/blob/main/QUICK_START.md) to generate your first reliability report.
2. [Try the trained-model example](https://github.com/harshal-paltse/sydrel/tree/main/examples/customer-churn) or the [independent CI gate demo](https://github.com/harshal-paltse/sydrel-ml-reliability-demo#local-quick-start) to explore healthy and degraded candidates.
3. [Share Alpha evaluation feedback](https://github.com/harshal-paltse/sydrel/issues/new?template=alpha_feedback.yml) (GitHub sign-in required). Failed setups and confusing instructions are valuable feedback too.

No server, dashboard, Docker or production deployment is required.
Keep secrets, private data and security vulnerabilities out of public issues;
see the [security policy](https://github.com/harshal-paltse/sydrel/blob/main/SECURITY.md).

---

## Verified GitHub Reliability Gate Demo

Try the [independent ML consumer demo](https://github.com/harshal-paltse/sydrel-ml-reliability-demo),
a separate, founder-maintained repository that installs the official
Sydrel v0.2.1 Alpha package from PyPI rather than importing this source tree.
It trains a scikit-learn customer churn model on synthetic data and
checks candidate evidence against a versioned reliability policy.

In a controlled test on December 24, 2026, a required reliability gate
failed on a degraded candidate pull request. A healthy manual experiment
on the **same candidate commit** passed without replacing the failed
required check or changing the pull request's `BLOCKED` merge state.

| Verified metric | Required degraded candidate | Healthy manual experiment |
|---|---:|---:|
| Reliability score | 60/100 | 100/100 |
| Model accuracy | 50% | 100% |
| Drifted features | 3 | 0 |
| Gate decision / CLI exit code | FAIL / 1 | PASS / 0 |

**Public evidence:**

- [Blocked pull request #2](https://github.com/harshal-paltse/sydrel-ml-reliability-demo/pull/2)
- [Required degraded reliability run](https://github.com/harshal-paltse/sydrel-ml-reliability-demo/actions/runs/51593074921)
- [Passing manual experiment on the same commit](https://github.com/harshal-paltse/sydrel-ml-reliability-demo/actions/runs/51640600324)
- [Active main-branch reliability ruleset](https://github.com/harshal-paltse/sydrel-ml-reliability-demo/rules/30425659)

The failed gate recommended batch quarantine; no deployment or remediation
was executed. Merge enforcement depends on correctly configured required
GitHub checks and reviewed workflow and policy code. The demo uses a
founder-maintained integration and synthetic data; it is not evidence of
third-party adoption, real-world model performance, or production readiness.

---

## Why Sydrel?

Traditional monitoring tools primarily focus on infrastructure
availability, application errors, latency, and resource usage.

Machine learning systems require additional reliability checks.

| Reliability Problem | Sydrel Capability |
|---|---|
| Unexpected input schema changes | Schema validation |
| Missing or invalid feature values | Data quality checks |
| Changing feature distributions | Statistical drift detection |
| Declining predictive performance | Model performance evaluation |
| Unreliable prediction confidence | Confidence and calibration analysis |
| Unsafe model promotion | Policy-based CI/CD reliability gates |
| Difficult incident investigation | Evidence-based incident diagnosis |
| Uncontrolled remediation | Governed remediation planning |

Sydrel is designed to complement existing MLOps and
observability infrastructure rather than replace it.

---

## Core Features

### Data Quality Validation

- Schema consistency checks.
- Missing-value detection.
- Data type validation.
- Feature range validation.
- Batch-level quality evaluation.

### Statistical Drift Detection

- Kolmogorov-Smirnov tests.
- Wasserstein distance.
- Population Stability Index (PSI).
- Chi-square tests.
- Jensen-Shannon divergence.
- Benjamini-Hochberg false discovery rate correction.
- Feature-level and dataset-level drift reporting.

### Model Performance Evaluation

- Ground-truth-based performance evaluation.
- Prediction confidence monitoring.
- Calibration metrics.
- Expected Calibration Error (ECE).
- Brier score.
- Feature importance stability analysis when data is available.

Ground-truth labels are required for supervised performance
metrics. Prediction confidence and reliability scores must
not be interpreted as model accuracy.

### Composite Reliability Score

- Unified reliability score from 0 to 100.
- Weighted reliability components.
- Health classification.
- Structured evaluation reports.

The reliability score summarizes configured reliability
signals and is not a guarantee of predictive accuracy,
model safety, or production readiness.

### Declarative Reliability Policies

- YAML-based reliability policies.
- Configurable reliability thresholds.
- Custom reliability rules.
- PASS, WARN, and FAIL gate decisions.
- Strict CI/CD enforcement.
- Machine-readable evaluation reports.

### Evidence-Based Incident Diagnosis

- Ranked root-cause hypotheses.
- Correlation of reliability signals.
- Incident summaries.
- Recommended remediation actions.

Diagnosis results represent evidence-based hypotheses,
not guaranteed causal explanations.

### Governed Remediation Planning

- Remediation recommendations.
- Dry-run evaluation.
- Environment-aware execution restrictions.
- Scoped authorization.
- Explicit application and verification callbacks.
- Isolated sandbox rollback support.
- In-memory execution audit records.

Live production and canary mutation integrations are not
supported during the Alpha release.

### Developer-First Interfaces

- Standalone Python library.
- Python SDK.
- Command-line interface.
- Reusable GitHub Actions reliability gate.
- Optional REST API.
- Optional web dashboard.

---

## How It Works

```text
Reference Dataset          Current Dataset / Telemetry
        |                             |
        +-------------+---------------+
                      |
                      v
            Sydrel Reliability Engine
                      |
        +-------------+-------------+
        |             |             |
        v             v             v
   Data Quality     Drift       Performance
     Checks        Detection     Evaluation
        |             |             |
        +-------------+-------------+
                      |
                      v
              Reliability Score
                      |
                      v
              Policy Evaluation
                      |
          +-----------+-----------+
          |           |           |
         PASS        WARN        FAIL
          |           |           |
          +-----------+-----------+
                      |
                      v
              Incident Diagnosis
                      |
                      v
            Remediation Recommendations
```

The same reliability engine is reused across the Python SDK,
CLI, CI/CD integration, and optional server.

---

## Five-Minute Quick Start

### Prerequisites

- Python 3.11 or newer.
- No Git checkout, server, database, Node.js or Docker is required
  for this standalone CLI example.

### 1. Create a Working Directory

```bash
mkdir sydrel-demo
cd sydrel-demo
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Linux / macOS:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install Sydrel from PyPI

Install the currently published Alpha release with CLI support:

```bash
python -m pip install "sydrel[cli]"
```

Verify the installation:

```bash
sydrel version
```

The command displays the installed Sydrel version. For reproducible installations, pin an exact published version.

### 4. Generate Example Data

Create a file named `generate_example.py`:

```python
import pandas as pd

reference = pd.DataFrame({
    "income": [50000 + (i % 10) * 1000 for i in range(200)],
    "age": [25 + (i % 20) for i in range(200)],
})

current = pd.DataFrame({
    "income": [50000 + (i % 10) * 1000 for i in range(120)],
    "age": [25 + (i % 20) for i in range(120)],
    "prediction": [i % 2 for i in range(120)],
    "actual": [i % 2 for i in range(120)],
    "confidence": [0.91] * 120,
})

reference.to_csv("ref.csv", index=False)
current.to_csv("cur.csv", index=False)

print("Example datasets generated successfully.")
```

Run:

```bash
python generate_example.py
```

These datasets contain synthetic predictions and labels
for demonstrating the reliability workflow. They do not
represent a trained or independently evaluated model.

### 5. Initialize a Reliability Policy

```bash
sydrel init --model-name credit-risk --out sydrel.yaml
```

Validate the policy:

```bash
sydrel policy-validate sydrel.yaml
```

### 6. Build a Reference Profile

```bash
sydrel profile ref.csv --model-name credit-risk --model-version v1 --out reference_profile.json
```

### 7. Run a Reliability Check

```bash
sydrel check cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence
```

Generate a JSON report:

```bash
sydrel check cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence --format json --out-file reliability-report.json
```

### 8. Diagnose Reliability Issues

```bash
sydrel diagnose cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence
```

Sydrel evaluates the available reliability signals,
applies the configured policy, and produces a structured
gate decision and incident diagnosis.

---

## Trained-Model Example: Customer Churn

For a complete external integration using a trained scikit-learn
classifier, see the [customer churn reliability demo](https://github.com/harshal-paltse/sydrel/tree/main/examples/customer-churn).
It installs the published Sydrel v0.2.1 package, trains a model on
synthetic data, evaluates independent healthy and corrupted batches,
and compares SDK and CLI gate decisions and remediation recommendations.

The demo is intended for Alpha-stage evaluation, not as a real-world
model performance benchmark. No remediation action is executed.

---

## Installation Options

For evaluation, install the released package from production PyPI:

```bash
python -m pip install sydrel
python -m pip install "sydrel[cli]"
```

Use a dedicated virtual environment. The first command installs the standalone SDK; the second includes CLI support.

TestPyPI is used for release verification, not as a general dependency index.


### Install from Source for Contributors

For development and contribution work, use a local Git checkout.

#### Prerequisites

- Python 3.11 or newer.
- Git.
- Node.js 24 recommended for the optional dashboard.
- Docker and Docker Compose only for containerized deployment.

#### 1. Clone the Repository

```bash
git clone https://github.com/harshal-paltse/sydrel.git
cd sydrel
git checkout main
```

#### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Linux / macOS:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

#### 3. Install Sydrel

Install with CLI support:

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[cli]"
```

Verify the installation:

```bash
sydrel version
```

Alternatively:

```bash
python -m sydrel.cli version
```

### Optional Dependency Groups (Source Installation)

Sydrel uses optional dependency groups so that developers
can install only the capabilities they need.

| Installation | Purpose |
|---|---|
| `pip install -e .` | Standalone reliability engine and SDK |
| `pip install -e ".[cli]"` | CLI and reporting tools |
| `pip install -e ".[parquet]"` | Parquet dataset support |
| `pip install -e ".[server]"` | Optional FastAPI server |
| `pip install -e ".[server,postgres]"` | Server with PostgreSQL support |
| `pip install -e ".[safe-models]"` | Optional safer model artifact support |
| `pip install -e ".[evidently]"` | Optional Evidently integration (Alpha) |
| `pip install -e ".[dev]"` | Development and testing tools |
| `pip install -e ".[all]"` | Bundled runtime extras, excluding Evidently |

### Optional Evidently Integration

Sydrel provides an optional Evidently adapter for tabular feature drift
evaluation. The standalone reliability engine, SDK, and CLI do not
require Evidently.

#### Development Environment Safety

Run installation and verification commands inside an isolated project
virtual environment. Do not install Sydrel development dependencies
into your system or user-level Python environment.

Create a dedicated virtual environment if one does not already exist:

```bash
python -m venv .venv
```

On Windows PowerShell, use the virtual environment interpreter
explicitly:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[evidently]"
```

On Linux or macOS, use:

```bash
./.venv/bin/python -m pip install -e ".[evidently]"
```

The remaining commands in this section assume that `python` refers
to the activated project virtual environment. Verify the interpreter
before installing dependencies.

```bash
python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
```

Do not execute installation commands merely to review this
documentation.

Install the optional integration from the cloned repository:

```bash
python -m pip install -e ".[evidently]"
```

To install the bundled runtime extras together with Evidently:

```bash
python -m pip install -e ".[all,evidently]"
```

The optional integration is also available from PyPI:

```bash
python -m pip install "sydrel[evidently]"
```

The current Alpha compatibility configuration is:

| Component | Compatibility |
|---|---|
| Python | 3.11 and 3.12 |
| Evidently | 0.7.23 |
| Pandas | 2.3.3 |
| Dependency group | `evidently` |
| Included in `all` | No |
| Minimum valid samples per feature | 30 |
| Default optional engine feature limit | 25 |

#### Input Validation

The optional adapter and legacy monitoring wrapper share input
validation and normalization.

- Require non-empty reference and current datasets.
- Reject duplicate feature names and missing required features.
- Require sufficient valid samples for every evaluated feature.
- Exclude the configured target column from feature drift evaluation.
- Accept compatible numerical strings for numerical reference features.
- Reject invalid and non-finite numerical values.
- Reject incompatible categorical feature types.
- Preserve compatible missing values when sufficient valid samples remain.
- Normalize copies without modifying the original input DataFrames.
- Reject numerical magnitudes greater than `2**53 - 1` before
  conversion to floating-point values.

The numerical magnitude restriction reduces unsafe floating-point
conversion risks. It does not guarantee arbitrary-precision arithmetic
or recover precision already lost during upstream data loading.

These validation rules apply to the optional adapter and legacy
monitoring wrapper. They do not redefine every standalone core API.

#### Drift Evaluation and Native Fallback

The optional adapter uses the modern Evidently report API and validates
the resulting dataset and feature-level drift metrics.

The current report parser supports K-S and Z-test p-value methods.
Unsupported methods, inconsistent reports, or evaluation failures
produce an unavailable result rather than an assumed healthy result.

The legacy monitoring wrapper can fall back to Sydrel's native drift
engine when Evidently is unavailable, unsupported, or exceeds its
configured feature limit.

The legacy wrapper evaluates all eligible features through the native
engine when the optional engine's 25-feature limit is exceeded.
Features are not silently truncated.

The standalone Evidently adapter does not automatically invoke the
native engine.

The two engines use different dataset-level decision rules:

| Engine | Dataset drift decision |
|---|---|
| Evidently | At least 50% of evaluated features are drifted |
| Sydrel native fallback | At least one evaluated feature is drifted |

These decision rules are not statistically equivalent. Consumers should
inspect the reported engine, decision rule where provided, and
feature-level evidence before comparing results.

Evidently feature drift scores currently represent p-values rather
than a normalized measure of drift magnitude. Native statistical
scores have different semantics.

#### Unavailable Results

Invalid inputs or unsuccessful evaluations must not be interpreted
as evidence of healthy data.

When a valid evaluation cannot be produced, the adapter or legacy
wrapper returns an unavailable result with fields such as:

```json
{
  "available": false,
  "drift_detected": null,
  "dataset_drift": null,
  "column_drift": {}
}
```

An error description is also provided. Consumers should check
`available` before interpreting drift results.

#### Compatibility Verification

The dedicated Evidently compatibility CI job is configured to verify
Python 3.11 and 3.12, pinned dependency versions, actual Evidently
runtime behavior, native fallback regression tests, dependency
consistency, and dependency security auditing.

To run the dedicated adapter verification from a compatible
development environment:

```bash
python -m pip install -e ".[all,dev,evidently]"
```

PowerShell:

```powershell
$env:SYDREL_REQUIRE_EVIDENTLY = "1"
python -m pytest tests/test_evidently_adapter.py -v
Remove-Item Env:SYDREL_REQUIRE_EVIDENTLY
```

Linux or macOS:

```bash
SYDREL_REQUIRE_EVIDENTLY=1 python -m pytest tests/test_evidently_adapter.py -v
```

The dedicated runtime tests cover identical datasets, compatible
numerical strings, numerical drift, categorical and boolean drift,
nullable features, target exclusion, and invalid input handling.

#### Windows Runtime Limitations

Successful package installation does not guarantee that all compiled
dependencies can be imported.

Windows Application Control policies may block compiled scikit-learn
extensions required by Evidently. In this situation, the optional
adapter reports that Evidently is unavailable.

The legacy monitoring wrapper can use the native Sydrel drift engine
when optional evaluation is unavailable, provided input validation
and native evaluation succeed.

Do not disable or bypass operating system security controls to enable
the optional integration.

Local Linux container testing has verified the pinned dependency
configuration on Python 3.11 and 3.12. The dedicated compatibility
CI matrix is configured for Linux.

Successful Linux verification does not establish native Windows
runtime compatibility.

The integration remains an Alpha capability. Compatibility with
other Evidently versions, arbitrary datasets, and all statistical
methods is not guaranteed.

---

## Python SDK

Use `sydrel.Monitor` directly inside Python pipelines,
notebooks, automated tests, and model evaluation workflows.

The standalone SDK does not require FastAPI, SQLAlchemy,
PostgreSQL, or Docker.

```python
import pandas as pd

from sydrel import GateStatus, Monitor, ReliabilityPolicy

reference_df = pd.read_csv("ref.csv")
current_df = pd.read_csv("cur.csv")

monitor = Monitor(
    reference_df,
    policy=ReliabilityPolicy(model_name="credit-risk"),
    model_name="credit-risk",
    model_version="v1",
)

bundle = monitor.check(
    current_df,
    y_pred=current_df["prediction"].tolist(),
    y_true=current_df["actual"].tolist(),
    confidences=current_df["confidence"].tolist(),
)

print("Health score:", round(bundle.report.health_score, 2))
print("Health status:", bundle.report.status.value)
print("Gate:", bundle.gate.status.value)
print("Exit code:", bundle.gate.exit_code)
print("Incident detected:", bundle.diagnosis.is_incident)

print(
    "Recommended action:",
    bundle.remediation_plan.recommended_action.value,
)

assert bundle.gate.status != GateStatus.FAIL
```

### Load a Saved Reference Profile

```python
from sydrel import Monitor

monitor = Monitor.from_files(
    "reference_profile.json",
    policy_path="sydrel.yaml",
)
```

`Monitor.from_files()` supports compact reference profiles
and supported raw tabular datasets.

Supported dataset formats include:

- CSV
- Parquet
- JSON
- JSONL

---

## CLI Reference

| Command | Description |
|---|---|
| `sydrel version` | Display the installed version |
| `sydrel init` | Generate a starter reliability policy |
| `sydrel policy-validate FILE` | Validate a YAML reliability policy |
| `sydrel profile REF_FILE` | Generate a reference data profile |
| `sydrel check CURRENT_FILE` | Evaluate reliability and enforce policy |
| `sydrel diagnose CURRENT_FILE` | Generate incident diagnosis and recommendations |
| `sydrel serve` | Start the optional FastAPI server |

### Reliability Check Options

| Option | Purpose |
|---|---|
| `--reference`, `-r` | Reference dataset or saved profile |
| `--policy`, `-p` | Reliability policy YAML |
| `--pred-col` | Prediction column |
| `--target-col` | Ground-truth target column |
| `--conf-col` | Prediction confidence column |
| `--prob-col` | Prediction probability column |
| `--format`, `-f` | Output format: table, JSON, or Markdown |
| `--strict` | Treat warnings as blocking failures |
| `--out-file` | Save the evaluation report |

View available options:

```bash
sydrel --help
sydrel check --help
sydrel diagnose --help
```

### Gate Exit Codes

| Gate Status | Default Exit Code | Strict Mode |
|---|---|---|
| PASS | 0 | 0 |
| WARN | 0 | 1 |
| FAIL | 1 | 1 |

These exit codes allow Sydrel to integrate with automated
build, testing, and model promotion workflows.

---

## CI/CD Integration

Sydrel is designed to act as a reliability gate within
machine learning development and deployment pipelines.

Instead of promoting a model based only on successful
training or application tests, engineering teams can
evaluate reliability against an explicit policy.

```text
Model Training
      |
      v
Automated Tests
      |
      v
Sydrel Reliability Gate
      |
      +---- PASS ----> Continue Pipeline
      |
      +---- WARN ----> Policy-Based Decision
      |
      +---- FAIL ----> Block Promotion
```

Example reliability gate command:

```bash
sydrel check cur.csv --reference reference_profile.json --policy sydrel.yaml --strict
```

Sydrel includes:

- GitHub Actions CI workflows.
- Python version compatibility testing.
- Core and API regression tests.
- Legacy compatibility tests.
- Linting and formatting checks.
- Dependency vulnerability auditing.
- Package build and installation smoke tests.
- Reliability gate success and failure tests.
- A reusable composite GitHub Action.

See the complete integration guide:

[GitHub Actions CI/CD Integration](https://github.com/harshal-paltse/sydrel/blob/main/docs/ci-integration.md)

Repository workflows:

- [Continuous Integration](https://github.com/harshal-paltse/sydrel/blob/main/.github/workflows/ci.yml)
- [TestPyPI Publishing](https://github.com/harshal-paltse/sydrel/blob/main/.github/workflows/publish.yml)
- [Production PyPI Publishing](https://github.com/harshal-paltse/sydrel/blob/main/.github/workflows/publish-pypi.yml)
- [Reusable Reliability Gate](https://github.com/harshal-paltse/sydrel/tree/main/.github/actions/sydrel-gate)

Successful CI validation does not replace independent
security review or workload-specific testing.

---

## Capability Status

Sydrel distinguishes implemented capabilities from
experimental adapters and future development targets.

| Status | Component | Description |
|---|---|---|
| Implemented | Core reliability engine | Data quality, statistical drift, performance evaluation, and reliability scoring |
| Implemented | Policy engine | Declarative YAML policies and PASS/WARN/FAIL decisions |
| Implemented | Python SDK | Standalone `Monitor` and structured `CheckBundle` |
| Implemented | CLI | Profiling, policy validation, reliability checks, and diagnosis |
| Implemented | Incident diagnosis | Ranked evidence-based root-cause hypotheses |
| Experimental / Alpha | Governed remediation | Planning, dry runs, scoped authorization, and isolated sandbox execution |
| Implemented / Alpha | FastAPI server | Authentication, model registration, telemetry ingestion, and evaluation snapshots |
| Implemented / Alpha | React dashboard | Model monitoring, reliability visualization, diagnosis, and API key management |
| Implemented | GitHub Actions CI | Automated testing, security checks, package smoke tests, and reliability gates |
| Implemented / Alpha | Docker Compose | Containerized server, dashboard, and PostgreSQL |
| Implemented | Safe artifact controls | Explicit unsafe-format opt-in, trusted checksums, and Skops type restrictions |
| Implemented / Alpha | Evidently adapter | Version-pinned optional integration with runtime regression coverage |
| Deprecated | Legacy backend functionality | Retained selectively for compatibility |
| Unsupported | Live production remediation | Not supported for Alpha deployments |
| Unsupported | Arbitrary pickle/joblib uploads | Rejected by the server API |
| Published / Alpha | Public PyPI distribution | Verified wheel and source distributions |
| Planned | Additional integrations | Driven by developer requirements and adoption |

Implemented features are available for evaluation.
This status does not imply enterprise production readiness
or independent security certification.

---

## Architecture

Sydrel follows a modular, developer-first architecture.

The standalone reliability engine is the foundation.
The CLI, SDK, CI/CD integration, server, and dashboard
reuse the same underlying reliability logic.

```text
+----------------------------------------------------+
|                 Developer Interfaces               |
|                                                    |
|    Python SDK      CLI      CI/CD Reliability Gate |
+-------------------------+--------------------------+
                          |
                          v
+----------------------------------------------------+
|                Sydrel Core Engine                  |
|                                                    |
|   Quality     Drift     Performance     Health     |
|                                                    |
|          Policy Engine     Incident Diagnosis      |
|                                                    |
|             Remediation Planning                   |
+-------------------------+--------------------------+
                          |
                          v
+----------------------------------------------------+
|                 Optional Adapters                  |
|                                                    |
|   Dataset I/O     Alerts     Artifact Loading      |
|                                                    |
|               Evidently Integration                |
+-------------------------+--------------------------+
                          |
                          v
+----------------------------------------------------+
|             Optional Platform Layer                |
|                                                    |
|     FastAPI       SQLAlchemy       PostgreSQL      |
|                                                    |
|             React TypeScript Dashboard             |
+----------------------------------------------------+
```

### Architectural Principles

- Core-first development.
- Minimal mandatory dependencies.
- Shared reliability logic across interfaces.
- Explicit configuration.
- Policy-driven decisions.
- Telemetry-first monitoring.
- Evidence-based diagnosis.
- Secure-by-default artifact handling.
- Human-governed remediation.
- Optional infrastructure components.

---

## Repository Structure

```text
sydrel/
├── src/
│   └── sydrel/
│       ├── core/
│       ├── quality/
│       ├── drift/
│       ├── performance/
│       ├── health/
│       ├── policy/
│       ├── diagnosis/
│       ├── remediation/
│       ├── sdk/
│       ├── cli/
│       ├── adapters/
│       └── server/
│
├── frontend/
├── backend/
├── docker/
│   └── docker-compose.yml
│
├── tests/
├── docs/
│   ├── ci-integration.md
│   └── legacy/
│
├── .github/
│   ├── actions/
│   │   └── sydrel-gate/
│   └── workflows/
│       ├── ci.yml
│       └── publish.yml
│
├── pyproject.toml
├── README.md
├── SECURITY.md
├── CONTRIBUTING.md
├── CHANGELOG.md
├── AGENTS.md
└── LICENSE
```

| Module | Responsibility |
|---|---|
| `core` | Domain models and shared contracts |
| `quality` | Schema and batch quality validation |
| `drift` | Reference profiles and statistical drift |
| `performance` | Model performance and calibration |
| `health` | Composite reliability scoring |
| `policy` | Reliability policy and gate evaluation |
| `diagnosis` | Evidence-based incident diagnosis |
| `remediation` | Governed planning and experimental execution |
| `sdk` | Developer-facing Python interfaces |
| `cli` | Command-line tooling |
| `adapters` | Dataset I/O and optional integrations |
| `server` | Optional FastAPI platform |
| `frontend` | Optional monitoring dashboard |
| `backend` | Legacy compatibility components |

---

## Optional Server & Dashboard

The server and dashboard are optional.

Developers can use Sydrel's standalone SDK and CLI
without installing or operating the platform layer.

### Local Development

#### Terminal 1 — Backend

Activate the project virtual environment and install
the required dependencies:

```bash
python -m pip install -e ".[cli,server]"
```

Start the server:

```bash
sydrel serve --host 127.0.0.1 --port 8001
```

API documentation:

```text
http://127.0.0.1:8001/docs
```

Health endpoint:

```text
http://127.0.0.1:8001/health
```

#### Terminal 2 — Frontend

```bash
cd frontend
npm ci
npm run dev
```

Open:

```text
http://localhost:5173
```

The local Vite development configuration proxies API
requests to the backend on port `8001`.

### Dashboard Capabilities

- Reliability overview.
- Model registration.
- Reference dataset management.
- Prediction telemetry ingestion.
- Reliability evaluation.
- Drift monitoring.
- Incident diagnosis.
- Policy gate results.
- Alert visibility.
- API key management.

The dashboard displays available evaluation results.
An empty dashboard or absence of alerts does not establish
that a model has been evaluated or is healthy.

### Authentication

The optional server implements:

- JWT-based user authentication.
- API key authentication.
- Argon2 password hashing.
- Role-based access control.
- Resource ownership controls.
- Explicit administrator bootstrap.

Supported roles:

- `admin`
- `analyst`
- `viewer`

Public registration creates analyst accounts and does
not grant administrator privileges.

Initial administrator provisioning requires a configured
`SYDREL_ADMIN_BOOTSTRAP_TOKEN` of at least 32 characters.

Use the Admin Setup interface or:

```text
POST /api/v1/auth/bootstrap-admin
```

Supply the configured token through the
`X-Bootstrap-Token` header.

Never expose bootstrap credentials in logs, source code,
or public documentation.

---

## Docker Deployment

Docker Compose provides an optional containerized
evaluation environment.

### Prerequisites

- Docker Engine or Docker Desktop.
- Docker Compose.
- Sufficient local CPU, memory, and disk resources.

### Configure Environment Variables

Copy `.env.example` to `.env`.

Linux / macOS:

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Configure strong values for:

```text
POSTGRES_PASSWORD
SYDREL_SECRET_KEY
```

Generate a cryptographically secure secret using:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Generate independent values for different credentials.

Never commit the `.env` file.

### Start Services

```bash
docker compose -f docker/docker-compose.yml up --build -d
```

Check container status:

```bash
docker compose -f docker/docker-compose.yml ps
```

View backend logs:

```bash
docker compose -f docker/docker-compose.yml logs backend
```

### Service Endpoints

| Service | Address |
|---|---|
| Dashboard | `http://localhost:5173` |
| API Server | `http://localhost:8000` |
| API Documentation | `http://localhost:8000/docs` |
| Health Endpoint | `http://localhost:8000/health` |
| PostgreSQL | Internal Compose network, port 5432 |

The backend and frontend are bound to localhost in
the supplied Compose configuration.

PostgreSQL is not published directly to the host.

### Stop Services

```bash
docker compose -f docker/docker-compose.yml stop
```

Do not remove database volumes unless you explicitly
intend to delete stored application data.

The Docker configuration is intended for controlled
evaluation and development. Production deployments
require additional infrastructure and security validation.

---

## Environment Variables

See [`.env.example`](.env.example) for the configuration
template.

| Variable | Default | Description |
|---|---|---|
| `SYDREL_ENV` | `development` | Application environment |
| `SYDREL_SECRET_KEY` | Development-only ephemeral secret | JWT signing secret; at least 32 characters in production |
| `SYDREL_ADMIN_BOOTSTRAP_TOKEN` | Unset | Administrator bootstrap token; at least 32 characters |
| `DATABASE_URL` | `sqlite:///./sydrel.db` | SQLAlchemy database connection URL |
| `SYDREL_UPLOAD_DIR` | `./.sydrel/uploads` | Reference dataset storage directory |
| `SYDREL_PUBLIC_METRICS` | `false` | Controls public metrics access |
| `SYDREL_ENABLE_LEGACY_ROUTES` | `false` | Enables deprecated compatibility routes |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Allowed browser origins |
| `VITE_API_URL` | `/api/v1` | Frontend API base URL |
| `SLACK_WEBHOOK_URL` | Optional | Slack alert destination |
| `SYDREL_WEBHOOK_URL` | Optional | Generic alert webhook destination |
| `POSTGRES_PASSWORD` | Required by Compose | PostgreSQL password |

For PostgreSQL installations using the `postgres` extra,
use the explicit SQLAlchemy driver:

```text
postgresql+psycopg2://USER:PASSWORD@HOST:5432/DATABASE
```

Do not expose actual database credentials in documentation,
logs, or source control.

---

## Security & Governance

Security is an architectural requirement for Sydrel.

### Telemetry-First Monitoring

Sydrel prioritizes prediction telemetry and reference
data profiles instead of requiring arbitrary executable
model artifacts.

Supported data formats include CSV, Parquet, JSON,
and JSONL.

### Safe Model Artifacts

The server rejects arbitrary uploads of:

- `.pkl`
- `.pickle`
- `.joblib`

Local pickle and joblib loading through `SafeArtifactLoader`
requires both:

- Explicit unsafe-format opt-in.
- A matching SHA-256 checksum from a trusted source.

Checksums verify integrity, not safety or authenticity.

Never deserialize untrusted pickle or joblib artifacts.

Skops artifacts containing untrusted types are rejected.

The loader processes the same bytes that were verified
and currently reads the entire artifact into memory.

### Governed Remediation Planning

Sydrel supports evidence-based remediation recommendations,
dry runs, and isolated sandbox execution.

The experimental remediation executor implements:

- Environment downgrade restrictions.
- Live-traffic protection override restrictions.
- Scoped authorization.
- Explicit application and verification callbacks.
- Approval consumption tracking within an executor instance.
- Post-execution verification.
- Sandbox-only automatic rollback.
- Execution audit records.

**Alpha limitations:**

- Approval consumption is stored in memory.
- Replay protection does not persist across executor
  instances, process restarts, or distributed workers.
- Audit records are not durable or tamper-proof.
- Callbacks must be trusted.
- Dry-run precheck callbacks must be read-only.
- Environment classification does not provide actual
  infrastructure isolation.

Live production and canary mutation integrations are
not supported during Alpha.

The experimental executor can execute authorized callbacks.
This deployment restriction is an operational requirement,
not a universal technical execution block.

### API Key Security

API keys are generated on the server using cryptographically
secure randomness.

- High-entropy random API tokens.
- SHA-256 digests for indexed authentication lookup.
- Plaintext token returned during creation.
- No complete plaintext token persisted by the creation endpoint.
- API key revocation support.
- Separate Argon2 password hashing.

### Webhook Security

Webhook dispatchers implement destination validation,
private and loopback network restrictions, link-local
and metadata IP restrictions, and disabled HTTP redirects
to reduce SSRF risks.

These controls are not a complete security guarantee.

### Vulnerability Reporting

Do not disclose security vulnerabilities through public
GitHub issues.

Report vulnerabilities privately through:

[GitHub Security Advisories](https://github.com/harshal-paltse/sydrel/security/advisories/new)

Read the complete [Security Policy](https://github.com/harshal-paltse/sydrel/blob/main/SECURITY.md) for
security controls, deployment recommendations, and
known limitations.

---

## Testing & Verification

### Python Development Setup

```bash
python -m pip install -e ".[cli,server,safe-models,dev]"
```

### Run Python Tests

```bash
python -m pytest tests/ -v --tb=short
```

### Linting

```bash
python -m ruff check src tests
```

### Formatting Validation

```bash
python -m ruff format --check src tests
```

### Dependency Consistency

```bash
python -m pip check
```

### Dependency Security Audit

```bash
python -m pip_audit
```

Unpublished or otherwise unauditable packages may be
skipped by dependency auditing tools.

### Package Build

```bash
python -m build
```

### Frontend Validation

```bash
cd frontend
npm ci
npm run typecheck
npm test
npm run build
npm audit
```

### Continuous Integration

GitHub Actions validates relevant repository changes
through automated tests, linting, formatting, dependency
auditing, package smoke tests, and reliability gate checks.

See:

[GitHub Actions CI Results](https://github.com/harshal-paltse/sydrel/actions/workflows/ci.yml)

Local operating system restrictions may prevent some
optional native dependencies from loading. Do not bypass
operating system security controls to run tests.

Passing automated tests does not establish that Sydrel
is free of vulnerabilities or ready for every production
workload.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Core Language | Python 3.11+ |
| Data Processing | NumPy, Pandas |
| Statistical Analysis | SciPy |
| Domain Validation | Pydantic |
| Policy Configuration | YAML |
| CLI | Typer, Rich |
| API | FastAPI, Uvicorn |
| Database | SQLAlchemy, SQLite, PostgreSQL |
| Data Storage | Parquet, PyArrow |
| Frontend | React, TypeScript, Vite |
| Authentication | JWT, Argon2, API Keys |
| Python Testing | Pytest |
| Frontend Testing | Vitest |
| Code Quality | Ruff |
| Security Auditing | pip-audit, npm audit, CodeQL, Dependabot |
| CI/CD | GitHub Actions |
| Containerization | Docker, Docker Compose |

---

## Roadmap

Sydrel follows a core-first development strategy.

Roadmap items represent intended development directions,
not guaranteed release commitments.

### Phase 1 — Alpha Foundation

- [x] Standalone reliability engine.
- [x] Data quality validation.
- [x] Statistical drift detection.
- [x] Model performance evaluation.
- [x] Composite reliability scoring.
- [x] Declarative reliability policies.
- [x] Python SDK.
- [x] Command-line interface.
- [x] Evidence-based incident diagnosis.
- [x] CI/CD reliability gates.
- [x] Optional API and dashboard.
- [x] Docker Compose configuration.
- [x] Package build and installation smoke tests.
- [ ] Final remediation security validation.
- [ ] Legacy compatibility cleanup.
- [ ] Optional adapter compatibility validation.
- [ ] End-to-end functional validation.
- [ ] Database persistence validation.
- [x] TestPyPI publication.
- [x] Official PyPI Alpha release.

### Phase 2 — Developer Adoption

- [ ] Improved onboarding and documentation.
- [ ] More real-world reliability examples.
- [ ] Additional reliability policy templates.
- [ ] External repository CI/CD integrations.
- [ ] Developer feedback and issue-driven improvements.
- [ ] API and SDK usability improvements.
- [ ] Expanded automated regression coverage.

### Phase 3 — Reliability Ecosystem

- [ ] Additional telemetry integrations.
- [ ] OpenTelemetry integration evaluation.
- [ ] MLflow integration evaluation.
- [ ] Additional monitoring and reporting adapters.
- [ ] Performance benchmarks.
- [ ] Scalability and operational validation.

### Phase 4 — Advanced Governance

- [ ] Durable approval storage.
- [ ] Distributed approval replay protection.
- [ ] Persistent remediation audit records.
- [ ] Trusted execution boundaries.
- [ ] Stronger action-specific authorization.
- [ ] Independent security validation.
- [ ] Controlled production remediation integrations.

Sydrel prioritizes developer adoption, reliability correctness,
security, and maintainability over unnecessary infrastructure
complexity.

---

## Project Philosophy

Sydrel is built around the following principles:

1. Reliability should be measurable.
2. Machine learning failures should be observable.
3. Reliability policies should be explicit.
4. Unsafe model promotion should be preventable.
5. Incident diagnosis should be evidence-based.
6. Remediation should be governed and verifiable.
7. Security should be part of the architecture.
8. Developers should not need unnecessary infrastructure.
9. Open-source software should be transparent and extensible.
10. Product capabilities and limitations should be documented honestly.

---

## Contributing

Contributions are welcome.

Sydrel is an open-source project and benefits from
developer feedback, bug reports, documentation improvements,
security reviews, and implementation contributions.

### Contribution Workflow

1. Read [CONTRIBUTING.md](https://github.com/harshal-paltse/sydrel/blob/main/CONTRIBUTING.md).
2. Review [AGENTS.md](https://github.com/harshal-paltse/sydrel/blob/main/AGENTS.md).
3. Check existing GitHub issues.
4. Fork the repository if required.
5. Create a focused feature or bug-fix branch.
6. Implement the proposed changes.
7. Add or update relevant tests.
8. Run linting and regression checks.
9. Open a pull request.
10. Address review feedback.

### Useful Links

- [Report a Bug](https://github.com/harshal-paltse/sydrel/issues)
- [Request a Feature](https://github.com/harshal-paltse/sydrel/issues)
- [Pull Requests](https://github.com/harshal-paltse/sydrel/pulls)
- [Contribution Guidelines](https://github.com/harshal-paltse/sydrel/blob/main/CONTRIBUTING.md)
- [Security Policy](https://github.com/harshal-paltse/sydrel/blob/main/SECURITY.md)
- [Changelog](https://github.com/harshal-paltse/sydrel/blob/main/CHANGELOG.md)

For security-sensitive issues, use the private vulnerability
reporting process described in `SECURITY.md`.

---

## Maintainer

Sydrel is maintained by
[Harshal Paltse](https://github.com/harshal-paltse)
and welcomes contributions from the open-source community.

---

## License

Sydrel is open-source software licensed under the
[MIT License](https://github.com/harshal-paltse/sydrel/blob/main/LICENSE).

See the `LICENSE` file for the complete license terms.

---

## Support the Project

If Sydrel is useful to your machine learning workflows:

- Star the repository.
- Report bugs and reliability issues.
- Suggest improvements.
- Share real-world use cases.
- Contribute documentation or code.

Your feedback helps shape the future development of Sydrel.

---

<p align="center">
  <img src="https://raw.githubusercontent.com/harshal-paltse/sydrel/main/assets/sydrel-logo-transparent.png" alt="Sydrel" width="180">
</p>

<p align="center">
  <strong>Sydrel — The Reliability Layer for AI.</strong>
</p>

<p align="center">
  Detect. Diagnose. Govern.
</p>

<p align="center">
  <a href="https://github.com/harshal-paltse/sydrel">
    GitHub Repository
  </a>
  ·
  <a href="https://github.com/harshal-paltse/sydrel/issues">
    Issues
  </a>
  ·
  <a href="https://github.com/harshal-paltse/sydrel/blob/main/CONTRIBUTING.md">
    Contribute
  </a>
</p>