# Evaluate Sydrel v0.2.1 Alpha

**The Reliability Layer for AI.** Start here if you want to try the published Python package without cloning or deploying Sydrel.

Sydrel checks tabular ML data quality, drift and model performance (where labels are available) against a reliability policy. You will generate a structured JSON reliability report and observe its gate decision. This Alpha smoke test uses synthetic data, not a trained model. It is not a production-readiness test.

## 1. Install the published package

Use Python 3.11 or 3.12. Create a new empty working directory outside existing projects. No Git checkout, database, server, Docker or Node.js is needed. Run commands individually and stop if installation fails.

Linux / macOS (use a Python 3.11 or 3.12 interpreter):

```bash
mkdir sydrel-demo
cd sydrel-demo
python3 --version
python3 -m venv .venv
./.venv/bin/python -m pip --isolated install --index-url https://pypi.org/simple/ "sydrel[cli]==0.2.1"
./.venv/bin/python -m pip check
./.venv/bin/sydrel version
```

Windows PowerShell (use `py -3.12` instead if Python 3.12 is installed):

```powershell
mkdir sydrel-demo
cd sydrel-demo
py -3.11 --version
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated install --index-url https://pypi.org/simple/ "sydrel[cli]==0.2.1"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\sydrel.exe version
```

Expected version: `sydrel 0.2.1`. No shell activation or execution-policy change is required. If dependencies are blocked by your platform security policy, do not weaken the policy; record the problem instead.

## 2. Generate synthetic example data

Save the following as `generate_example.py`:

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
```

## 3. Initialize, profile and check

Linux / macOS:

```bash
./.venv/bin/python generate_example.py
./.venv/bin/sydrel init --model-name credit-risk --out sydrel.yaml
./.venv/bin/sydrel policy-validate sydrel.yaml
./.venv/bin/sydrel profile ref.csv --model-name credit-risk --model-version v1 --out reference_profile.json
./.venv/bin/sydrel check cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence --format json --out-file reliability-report.json
echo "CLI exit code: $?"
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe generate_example.py
.\.venv\Scripts\sydrel.exe init --model-name credit-risk --out sydrel.yaml
.\.venv\Scripts\sydrel.exe policy-validate sydrel.yaml
.\.venv\Scripts\sydrel.exe profile ref.csv --model-name credit-risk --model-version v1 --out reference_profile.json
.\.venv\Scripts\sydrel.exe check cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence --format json --out-file reliability-report.json
Write-Host "CLI exit code: $LASTEXITCODE"
```

Open `reliability-report.json` in a text editor. Record the actual gate decision and exit code rather than assuming success. On setup failure, record the error; do not replace the published package with a source checkout.

| Gate decision | Default exit code | Strict mode |
|---|---:|---:|
| PASS | 0 | 0 |
| WARN | 0 | 1 |
| FAIL | 1 | 1 |

## 4. Diagnose the result

Linux / macOS:

```bash
./.venv/bin/sydrel diagnose cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence
```

Windows PowerShell:

```powershell
.\.venv\Scripts\sydrel.exe diagnose cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence
```

Inspect the available reliability signals and recommendations. Do not execute remediation against real systems.

## 5. Try a trained model or CI integration

- [Customer churn example](https://github.com/harshal-paltse/sydrel/tree/main/examples/customer-churn): a trained scikit-learn model with synthetic data.
- [Independent ML consumer demo](https://github.com/harshal-paltse/sydrel-ml-reliability-demo#local-quick-start): follow the consumer README to compare healthy PASS (exit 0), degraded FAIL (exit 1), and operational errors (exit 2 in the consumer runner). The demonstrated environment is Linux with Python 3.12; Windows and macOS consumer runs are exploratory.
- [CI integration guide](https://github.com/harshal-paltse/sydrel/blob/main/docs/ci-integration.md): integrate the reusable gate into a sandbox project.

These demos are founder-maintained, use synthetic data and do not deploy or remediate production systems. The standalone smoke test above does not itself demonstrate required GitHub check enforcement.

## 6. Share voluntary Alpha feedback

[Submit Alpha evaluation feedback](https://github.com/harshal-paltse/sydrel/issues/new?template=alpha_feedback.yml) (GitHub sign-in required), or visit [GitHub Issues](https://github.com/harshal-paltse/sydrel/issues).

Record the time from starting setup to generating the first JSON report, your OS and Python version, the actual gate result, and what helped or blocked you. Partial attempts and unsuccessful installs are useful. Share only redacted summaries. Public issues must not contain credentials, private code, raw data, model artifacts or sensitive personal information. Report security vulnerabilities privately using the [security policy](https://github.com/harshal-paltse/sydrel/blob/main/SECURITY.md).

## Contributing or running the optional dashboard

- [Install from source for contributors](https://github.com/harshal-paltse/sydrel#install-from-source-for-contributors)
- [Optional server and dashboard](https://github.com/harshal-paltse/sydrel#optional-server--dashboard)
- [Contributing guide](https://github.com/harshal-paltse/sydrel/blob/main/CONTRIBUTING.md)

Sydrel is Alpha, intended for developer evaluation. Production readiness, distributed execution and enterprise-scale operation have not been fully validated.
