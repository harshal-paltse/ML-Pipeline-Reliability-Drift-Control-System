# CI/CD Integration Guide (`sydrel-gate`)

Use Sydrel's composite GitHub Action (`.github/actions/sydrel-gate`) in any external ML repository to block model promotion or deployment when data quality, drift, confidence, or reliability policy checks fail.

> **Current Release Stage (Alpha):** Published Sydrel versions are available on [PyPI](https://pypi.org/project/sydrel/). External repositories should pin `.github/actions/sydrel-gate` to a reviewed commit SHA (or use `install-source: git:<40-char-sha>`) rather than assuming `pyproject.toml` exists in the caller repository or using floating branch refs.

---

## External Repository Workflow Example

```yaml
name: ML Release & Deployment

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

permissions: {}

jobs:
  reliability-gate:
    name: Sydrel Reliability Gate
    runs-on: ubuntu-latest
    permissions:
      contents: read

    steps:
      - name: Checkout caller ML repository
        uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0

      - name: Evaluate batch reliability against policy
        id: sydrel
        uses: harshal-paltse/sydrel/.github/actions/sydrel-gate@<REVIEWED_SYDREL_COMMIT_SHA>
        with:
          current-file: data/eval_batch.parquet
          reference: profiles/baseline_reference_profile.json
          policy: sydrel.yaml
          pred-col: prediction
          target-col: actual
          conf-col: confidence
          strict: "false"
          sydrel-version: "0.2.1"
          install-source: action-checkout
          artifact-name: ml-reliability-report

  deploy:
    name: Promote & Deploy Model
    runs-on: ubuntu-latest
    needs: [reliability-gate]
    if: github.ref == 'refs/heads/main'
    permissions:
      contents: read

    steps:
      - name: Deploy verified model
        run: echo "Reliability gate passed; proceeding with model promotion."
```

---

## How External Invocation Works Safely

1. **Zero dependency on caller's `pyproject.toml`:** By default (`install-source: action-checkout`), the action installs `sydrel[cli]` directly from `${{ github.action_path }}/../../..` into `${{ runner.temp }}/sydrel-gate-venv`, verifying `name = "sydrel"` and matching `version` in Sydrel's `pyproject.toml`. For PyPI installation, callers can use matching published versions (for example, `install-source: pypi:0.2.0` with `sydrel-version: "0.2.0"`) (or pin a commit with `install-source: git:<40-char-sha>` or verified wheel with `install-source: wheel:<path>` + `wheel-sha256`).
2. **Deployment blocking:** `sydrel check` returns exit code `1` whenever any `fail`-level policy rule triggers (or a `warn`-level rule when `strict: "true"`). Because `deploy` declares `needs: [reliability-gate]`, policy failures automatically prevent deployment.
3. **Sanitized artifact uploads:** Both Markdown and JSON reports are sanitized to strip runner paths and redact accidental credentials/API keys before being appended to `$GITHUB_STEP_SUMMARY` and uploaded via `actions/upload-artifact` (retained 14 days, even when the gate fails).
4. **Input injection hardening:** All action inputs are passed through environment variables inside bash scripts instead of raw `${{ inputs.* }}` string interpolation.
