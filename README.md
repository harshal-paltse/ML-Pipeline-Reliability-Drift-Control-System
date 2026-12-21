<p align="center">
  <img src="./sydrel-logo2.png" alt="Sydrel" width="500">
</p>
<h3 align="center">The Reliability Layer for AI.</h3>
<p align="center">Open-source, telemetry-first reliability infrastructure for detecting, diagnosing, and safely gating tabular ML pipeline issues in CI/CD and production.</p>

<p align="center">
  <a href="https://github.com/harshal-paltse/sydrel/actions/workflows/ci.yml"><img src="https://github.com/harshal-paltse/sydrel/actions/workflows/ci.yml/badge.svg?branch=feat%2Fsydrel-core-engine" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0D7377" alt="MIT" /></a>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.104+-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-18-20232A?logo=react" alt="React" />
</p>
<p align="center">
  <a href="#five-minute-quick-start">Quick Start</a> ·
  <a href="#python-sdk-monitor">Python SDK</a> ·
  <a href="#cli-reference">CLI</a> ·
  <a href="#capability-status">Status</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#optional-server--dashboard">Server & UI</a> ·
  <a href="#security--governance">Security</a>
</p>

---

## Overview

Machine learning pipelines fail silently when schemas break, upstream distributions shift, confidence degrades, or ground-truth performance drops. **Sydrel** provides one unified, telemetry-first reliability engine across:

1. **Standalone Python Library & SDK** (`sydrel.Monitor`, zero web/DB dependencies)
2. **Typer + Rich CLI** (`sydrel init`, `profile`, `policy-validate`, `check`, `diagnose`, `serve`)
3. **Declarative Policy & CI/CD Gates** (`ReliabilityPolicy`, `PolicyEngine`, `.github/actions/sydrel-gate/`)
4. **Evidence-Based Incident Diagnosis & Governed Remediation Planning** (`DiagnosisEngine`, `RemediationExecutor`)
5. **Optional Centralized Server & React Dashboard** (`sydrel.server`, `frontend/`)

> **Pre-Release Stage (`0.2.0`):** Sydrel `0.2.0` is under active stabilization on branch `feat/sydrel-core-engine` and is **not yet published to PyPI**. Install from source inside an isolated virtual environment (`.venv`). See [Capability Status](#capability-status) for implemented vs. experimental/unsupported features.

---

## Five-Minute Quick Start

Requires **Python 3.11+** and **Git** (plus **Node.js 20+** only if running the optional React UI).

```bash
git clone https://github.com/harshal-paltse/sydrel.git
cd sydrel
git checkout feat/sydrel-core-engine

python -m venv .venv
```

Activate the virtual environment:
- **Linux / macOS:** `source .venv/bin/activate`
- **Windows PowerShell:** `.\.venv\Scripts\Activate.ps1`

Install Sydrel with CLI support (or add `server,safe-models,dev` extras as needed):

```bash
pip install --upgrade pip
pip install -e ".[cli]"
sydrel version
```

Run a complete local reliability check using synthetic CSV data:

```bash
python - <<'PY'
import pandas as pd

ref = pd.DataFrame({
    "income": [50000 + (i % 10) * 1000 for i in range(200)],
    "age": [25 + (i % 20) for i in range(200)],
})
cur = pd.DataFrame({
    "income": [50000 + (i % 10) * 1000 for i in range(120)],
    "age": [25 + (i % 20) for i in range(120)],
    "prediction": [i % 2 for i in range(120)],
    "actual": [i % 2 for i in range(120)],
    "confidence": [0.91] * 120,
})
ref.to_csv("ref.csv", index=False)
cur.to_csv("cur.csv", index=False)
PY

sydrel init --model-name credit-risk --out sydrel.yaml
sydrel policy-validate sydrel.yaml
sydrel profile ref.csv --model-name credit-risk --model-version v1 --out reference_profile.json
sydrel check cur.csv --reference reference_profile.json --policy sydrel.yaml --pred-col prediction --target-col actual --conf-col confidence
```

`sydrel check` exits `0` on `PASS`/`WARN` and exits `1` when a blocking reliability SLO fails (or on `WARN` with `--strict`), allowing CI/CD workflows to gate model promotion automatically.

---

## Python SDK (`Monitor`)

Use `sydrel.Monitor` directly in Python pipelines or automated tests without FastAPI, SQLAlchemy, PostgreSQL, or Docker:

```python
import pandas as pd
from sydrel import GateStatus, Monitor, ReliabilityPolicy

ref_df = pd.read_csv("ref.csv")
cur_df = pd.read_csv("cur.csv")

monitor = Monitor(
    ref_df,
    policy=ReliabilityPolicy(model_name="credit-risk"),
    model_name="credit-risk",
    model_version="v1",
)

bundle = monitor.check(
    cur_df,
    y_pred=cur_df["prediction"].tolist(),
    y_true=cur_df["actual"].tolist(),
    confidences=cur_df["confidence"].tolist(),
)

print("Health score:", round(bundle.report.health_score, 2), bundle.report.status.value)
print("Gate:", bundle.gate.status.value, "exit_code=", bundle.gate.exit_code)
print("Diagnosis incident:", bundle.diagnosis.is_incident)
print("Recommended plan:", bundle.remediation_plan.recommended_action.value)
assert bundle.gate.status != GateStatus.FAIL
```

`Monitor.from_files("reference_profile.json", policy_path="sydrel.yaml")` loads either a compact `ReferenceProfile` JSON or a raw tabular dataset (`.parquet`, `.csv`, `.json`, `.jsonl`).

---

## CLI Reference

| Command | Purpose | Notable Flags & Exit Behavior |
|---|---|---|
| `sydrel version` | Print installed version | Exits `0` |
| `sydrel init` | Create starter `sydrel.yaml` | `--out / -o`, `--model-name`, `--force` |
| `sydrel policy-validate FILE` | Validate `sydrel.yaml` schema | Exits `1` if YAML/policy invalid |
| `sydrel profile REF_FILE` | Build compact `ReferenceProfile` JSON | `--out / -o`, `--model-name`, `--model-version`, `--target-col`, `--task-type` |
| `sydrel check CURRENT_FILE` | Evaluate quality, drift, performance, policy gate & diagnosis | `-r / --reference`, `-p / --policy`, `--pred-col`, `--target-col`, `--conf-col`, `--prob-col`, `-f / --format (table\|json\|markdown)`, `--strict`, `--out-file`; exits `1` on fail |
| `sydrel diagnose CURRENT_FILE` | Print ranked root-cause hypotheses & remediation plan | `-r / --reference`, `-p / --policy`, `--pred-col`, `--target-col`, `--conf-col`, `-f / --format (table\|json)` |
| `sydrel serve` | Launch optional FastAPI server (`sydrel[server]`) | `--host` (default `127.0.0.1`), `--port` (default `8000`), `--reload` |

---

## Capability Status

Sydrel separates verified capabilities from optional adapters, removed legacy patterns, and future roadmap items:

| Status | Component / Interface | Notes |
|---|---|---|
| **Implemented** | Core reliability engine (`src/sydrel/{core,quality,drift,performance,health}/`) | Schema/null/range/type checks, KS + Wasserstein + PSI + Chi-square/JS + Benjamini-Hochberg FDR drift, labeled/unlabeled metrics, ECE/Brier calibration, composite 0–100 score |
| **Implemented** | Policy engine & Python SDK (`sydrel.policy`, `sydrel.Monitor`) | Declarative YAML SLOs, custom rules, pass/warn/fail exit codes, `CheckBundle` |
| **Implemented** | Typer + Rich CLI (`sydrel`) | Tested end-to-end (`version`, `init`, `profile`, `policy-validate`, `check`, `diagnose`) |
| **Implemented** | Incident diagnosis & governed remediation (`sydrel.diagnosis`, `sydrel.remediation`) | Ranked root-cause hypotheses; `sandbox`/`canary`/`production` isolation; cryptographic human `RemediationApproval` required for live mutations; sandbox-only auto-rollback |
| **Implemented** | Optional FastAPI server & React TypeScript dashboard (`sydrel.server`, `frontend/`) | JWT + hashed `X-API-Key` auth, `X-Bootstrap-Token` admin setup, telemetry ingest, evaluation snapshots, SSRF-hardened alerts, Vitest integration tests |
| **Implemented (CI pending remote run)** | GitHub Actions CI & reusable gate (`.github/actions/sydrel-gate/`, `.github/workflows/ci.yml`) | SHA-pinned actions, least-privilege permissions, external-repo gate; verified locally, pending remote GitHub runner confirmation ([docs/ci-integration.md](docs/ci-integration.md)) |
| **Optional / Needs Fix** | Evidently AI adapter (`src/sydrel/adapters/evidently_adapter.py`) | Core engine does not need Evidently; live Evidently `0.4.16` execution currently hits `KeyError: 'metric_args'` in `run_evidently_drift` (fallback path remains unaffected) |
| **Unsupported / Removed** | Arbitrary `.pkl`/`.joblib` uploads, Firebase auth, legacy `/predict` & `/analytics` | Binary pickle/joblib deserialization is blocked by default; `backend/` retains a legacy compatibility shim disabled by default on `sydrel.server` |
| **Planned** | PyPI release, OpenTelemetry/MLflow/Prometheus exporters, Redis/Kafka event streaming | Design targets only — not yet implemented or validated for scale |

> Sydrel is early-stage (`0.2.0`) open-source software; do not assume multi-tenant or high-throughput production readiness without load testing and independent security review in your own environment.

---

## Architecture

```text
sydrel/
├── src/sydrel/                 # Installable Python package (`pyproject.toml`)
│   ├── core/                   # Pure Pydantic domain contracts & health types
│   ├── quality/                # Schema validation & batch quality checks
│   ├── drift/                  # ReferenceProfile builder & statistical drift detectors
│   ├── performance/            # Supervised, confidence, calibration & importance scoring
│   ├── health/                 # Weighted composite 0–100 health scorer
│   ├── policy/                 # YAML ReliabilityPolicy & CI/CD GateDecision evaluator
│   ├── diagnosis/              # Evidence-correlating IncidentDiagnosis engine
│   ├── remediation/            # Environment-isolated RemediationExecutor & SafeArtifactLoader
│   ├── sdk/                    # `Monitor` & `CheckBundle` developer SDK
│   ├── cli/                    # Typer + Rich CLI (`sydrel`)
│   ├── adapters/               # Safe Parquet/CSV/JSON I/O, SSRF-hardened alerts, optional Evidently
│   └── server/                 # Optional FastAPI + SQLAlchemy 2.0 platform (`sydrel[server]`)
├── frontend/                   # Optional React 18 + Vite + TypeScript + Tailwind UI
├── backend/                    # Legacy compatibility entrypoint shim (`main.py` -> `sydrel.server`)
├── docker/docker-compose.yml   # Postgres + server + Nginx-served Vite frontend
├── .github/actions/sydrel-gate # Reusable composite CI/CD reliability gate action
├── docs/ci-integration.md      # External repository GitHub Actions integration guide
└── tests/                      # Unit, policy/remediation, SDK/CLI, API, security & CI gate tests
```

---

## Optional Server & Dashboard

### Local Development

```bash
# Terminal 1 — FastAPI server (requires `pip install -e ".[cli,server]"`)
pip install -e ".[cli,server]"
sydrel serve --host 127.0.0.1 --port 8000
```

In `production` (`SYDREL_ENV=production`), `SYDREL_SECRET_KEY` (`>= 32` characters) is strictly required. To create the initial admin account safely, set `SYDREL_ADMIN_BOOTSTRAP_TOKEN` (`>= 12` characters) and use the **Admin Setup** tab in the UI or `POST /api/v1/auth/bootstrap-admin` with `X-Bootstrap-Token` (public `/api/v1/auth/register` always creates `analyst` users, never admins).

```bash
# Terminal 2 — React + Vite dashboard
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` to `http://localhost:8000`; Swagger UI is at `http://localhost:8000/docs`).

### Docker Compose

Copy `.env.example` to `.env`, set strong `POSTGRES_PASSWORD` and `SYDREL_SECRET_KEY` values, and run:

```bash
docker compose -f docker/docker-compose.yml up --build
```

Services defined in [`docker/docker-compose.yml`](docker/docker-compose.yml):
- **Dashboard:** `http://localhost:5173`
- **API Server:** `http://localhost:8000`
- **PostgreSQL:** `localhost:5432`

---

## Environment Variables

See [`.env.example`](.env.example) for the complete template. Key variables used by `sydrel.server` and `sydrel.adapters.alerts`:

| Variable | Default | Description |
|---|---|---|
| `SYDREL_ENV` | `development` | Environment (`development`, `test`, `staging`, `production`) |
| `SYDREL_SECRET_KEY` | Dev-only ephemeral | Required `>= 32` char JWT signing secret in `production` |
| `SYDREL_ADMIN_BOOTSTRAP_TOKEN` | Unset (disabled) | Required `>= 12` char one-time header token for `POST /api/v1/auth/bootstrap-admin` |
| `DATABASE_URL` | `sqlite:///./sydrel.db` | SQLAlchemy database URL (PostgreSQL in Compose/production) |
| `SYDREL_UPLOAD_DIR` | `./.sydrel/uploads` | Base directory for validated CSV/Parquet/JSON reference uploads |
| `SYDREL_PUBLIC_METRICS` | `false` | Keep `false` so `/metrics` requires authentication |
| `SYDREL_ENABLE_LEGACY_ROUTES` | `false` | Opt-in flag for deprecated `/api/v1/predictions/*` shim routes |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Comma-separated allowed browser origins |
| `VITE_API_URL` | `/api/v1` | Optional frontend build/dev API base URL |
| `SLACK_WEBHOOK_URL` / `SYDREL_WEBHOOK_URL` | Optional | SSRF-validated HTTPS alert webhook destinations |

---

## Security & Governance

- **Telemetry-First, Safe Artifacts:** `.pkl`, `.pickle`, and `.joblib` uploads are rejected by the server API and blocked by default in `SafeArtifactLoader`. Prefer `.parquet`, `.csv`, `.json`, `.jsonl` data profiles or SHA-256 verified `.skops` files. Local pickle/joblib loading requires explicit opt-in and a matching SHA-256 checksum obtained from a trusted source. Checksums verify integrity, not safety. Skops artifacts containing untrusted types are rejected. Artifact loading currently reads the entire file into memory.
- **Human-Authorized Production Remediation:** `RemediationExecutor` strictly isolates `sandbox`, `canary`, and `production` environments. Production mutations require a cryptographically verified `RemediationApproval` bound to action, environment, model, version, and expiration (`dry_run=True` and `.plan()` remain available without live credentials).
- **SSRF Protection:** Webhook dispatchers reject non-HTTPS destinations (unless explicitly opted in), private/loopback/link-local/metadata IPs, and HTTP redirects.
- See [SECURITY.md](SECURITY.md) for vulnerability reporting and deployment checklists.

---

## Testing & Verification

```bash
# Python tests inside .venv (`pip install -e ".[cli,server,safe-models,dev]"`)
pytest tests/ -v --tb=short

# Frontend checks (`cd frontend`)
npm ci
npm run typecheck
npm run build
npm test
```

*(Note for Windows environments enforcing Application Control: run Rollup builds using the pinned `@rollup/wasm-node` override in `frontend/package.json` and run `pytest` inside `.venv`.)*

---

## Contributing & License

Read [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md), create a feature branch, run relevant tests, and open a pull request on [GitHub Issues](https://github.com/harshal-paltse/sydrel/issues) / [Pull Requests](https://github.com/harshal-paltse/sydrel/pulls).

Licensed under the [MIT License](LICENSE).

<p align="center"><strong>Sydrel — The Reliability Layer for AI.</strong></p>
