# Customer churn reliability demo

This example uses the **published Sydrel v0.2.1 Alpha** package with a
trained scikit-learn model. It runs independently of Sydrel's source tree,
server, database, dashboard, and model-upload API.

The classifier is a logistic regression pipeline with standardization,
trained on 2,400 deliberately separable synthetic records. The reference
and healthy evaluation cohorts each contain 1,200 independently generated
records with matched marginal distributions. The degraded batch simulates
corrupted inputs by adding 100 to monthly sessions and tenure and subtracting
30 from support requests, retaining the original ground-truth labels.
Predictions and confidence scores come from the trained model.

## Run the example

Use Python 3.12 in a new virtual environment. The example's dependencies are
pinned to the versions used in the verified Linux demonstration. Run the
following commands from this example directory.

Linux / macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip --isolated install --index-url https://pypi.org/simple/ --only-binary=:all: --report installation-report.json -r requirements.txt
python -m pip check
python -I -B run_demo.py --installation-report installation-report.json --output-dir demo-output
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated install --index-url https://pypi.org/simple/ --only-binary=:all: --report installation-report.json -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -I -B run_demo.py --installation-report installation-report.json --output-dir demo-output
```

Use a new output directory name for each run. The script refuses to overwrite
an existing directory. The output files and installation report should not
be committed.

A fresh installation is required so pip records Sydrel in the installation
report. The script verifies the imported package version, installation
location, and official wheel SHA256. It accepts a byte-identical local wheel
if pip records its local path and digest and the wheel is available for
verification. The tested environment was Linux. Windows or macOS may
require additional compatibility checks; do not disable OS security controls
to run this example.

## Expected results

| Metric | Healthy batch | Degraded batch |
| --- | --- | --- |
| Model accuracy | 100% | 50% |
| Average model confidence (rounded) | 99.98% | 100% |
| Sydrel health score | 100/100 | 60/100 |
| Drift score | 0.0 | 1.0 |
| Drifted features | 0/3 | 3/3 |
| Reliability gate | PASS | FAIL |
| CLI check exit code | 0 | 1 |
| Recommended action | notify_only | quarantine_batch |
| Human approval required | No | Yes |

The demo compares SDK and CLI business results and verifies the accuracy
floor, drift failures, evidence-based incident diagnosis, and the v0.2.1
mixed-signal remediation correction. The degraded batch has low model
accuracy despite high model confidence. Its primary suspected cause is
covariate shift, with secondary evidence of upstream data corruption.
The planner recommends quarantining potentially unsuitable data rather
than prematurely retraining.

The demo process exits successfully only when both expected gate outcomes
and their reports are verified. The degraded batch's **CLI check** exits
with code 1; that expected blocking result is treated as success by the
test harness. The separate CLI diagnose command returns the diagnosis;
use check, not diagnose, as the blocking deployment gate.

## Inspect the generated evidence

- `demo-output/integration-summary.json`: combined verification summary.
- `demo-output/model-metrics.json`: independent scikit-learn metrics.
- `demo-output/healthy-sdk-report.json` and `degraded-sdk-report.json`:
  structured reports including gate decisions, diagnosis and remediation plan.
- `demo-output/healthy-cli-report.json` and `degraded-cli-report.json`:
  corresponding CLI outputs.
- `demo-output/degraded-diagnose.json`: standalone CLI diagnosis.
- CSV datasets, policy, reference profile and command logs.

Numeric results and report metadata may vary with dependency versions and
platforms. The datasets are synthetic and deliberately separable; this example
does not establish real-world model performance, production readiness, or
actual deployment safety. Ground-truth labels are available in this test;
deployments with delayed labels need appropriate alternative policies.
No remediation action is executed, no live traffic is affected, and no
trained model artifact is serialized or uploaded.
