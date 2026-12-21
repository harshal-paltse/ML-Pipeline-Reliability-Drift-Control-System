# Sydrel Engineering Instructions (`AGENTS.md`)

> **Sydrel** — *The Reliability Layer for AI*
> Repository: `https://github.com/harshal-paltse/sydrel`
> Active Development Branch: `feat/sydrel-core-engine` | License: MIT

This document defines the permanent engineering, architectural, security, Git, and workflow rules for all contributors and AI coding agents operating in this repository.

---

## 1. Product Vision & Scope

Sydrel is a developer-first, open-source ML reliability toolkit focused on detecting, diagnosing, and safely remediating reliability problems in tabular machine learning pipelines before deployment and during production.

Target product interfaces (all sharing one core engine):
1. **Standalone Python library** (`src/sydrel/`: `core`, `quality`, `drift`, `performance`, `health`, `policy`, `diagnosis`, `remediation`)
2. **Python SDK** (`sydrel.Monitor`, `CheckBundle`)
3. **Command-line interface** (`sydrel` via Typer + Rich in `src/sydrel/cli/`)
4. **CI/CD reliability gates** (policy exit codes, Markdown summaries, `.github/actions/sydrel-gate/`)
5. **Framework & observability integrations** (`src/sydrel/adapters/`)
6. **Optional centralized monitoring platform** (`src/sydrel/server/` FastAPI + SQLAlchemy, `frontend/` React + TypeScript)
7. **Evidence-based incident diagnosis** (`DiagnosisEngine` correlating schema, quality, drift, confidence, calibration, and performance)
8. **Human-approved, verified remediation** (`RemediationExecutor` with strict environment separation across `sandbox`/`canary`/`production`, dry-run mode, verifiable human approval metadata, post-checks, audit logging, and isolated-sandbox-only rollback)

---

## 2. Architecture Rules

1. **Zero Infrastructure Coupling in Core:**
   - Core modules (`src/sydrel/{core,quality,drift,performance,health,policy,diagnosis,remediation,sdk,cli}/`) **must not** import or depend on:
     - `fastapi` / `starlette` / `uvicorn`
     - `react` / frontend packages
     - `sqlalchemy` / `psycopg2` / PostgreSQL
     - `redis`
     - `kafka` / `celery`
     - Cloud-provider SDKs (AWS, GCP, Azure)
   - Optional infrastructure belongs strictly in `src/sydrel/server/`, `src/sydrel/adapters/`, or optional extras in `pyproject.toml`.
2. **Single Source of Truth:**
   - The SDK, CLI, CI gate, FastAPI server, and integrations **must** reuse the same core reliability engine (`evaluate_health`, `detect_drift`, `validate_batch_quality`, `evaluate_performance`, `PolicyEngine`, `DiagnosisEngine`, `RemediationExecutor`). Never reimplement drift, quality, scoring, or policy logic inside API routes or scripts.
3. **Telemetry-First Design:**
   - Reliability checks operate on tabular feature batches, reference profiles (`ReferenceProfile`), predictions, probabilities, confidences, and ground-truth labels—never requiring arbitrary model binary deserialization.

---

## 3. Engineering & Code Quality Rules

- **Modularity & Simplicity:** Prefer small, focused functions, shallow nesting, and clear module boundaries. Avoid premature abstraction and avoid duplicating logic across modules.
- **Strict Type Hints:** Annotate all public Python functions, methods, classes, and return types. Use Pydantic v2 models (`ConfigDict(protected_namespaces=())` where fields start with `model_`) for domain contracts and configuration.
- **Naming & Documentation:** Use descriptive names and write concise docstrings on every public module, class, and function. Comment the non-obvious *why*, not the *what*.
- **Separation of Concerns:** Keep statistical/domain logic pure and side-effect-free (no filesystem writes, DB commits, or network calls on module import). Isolate I/O, persistence, and HTTP transport in adapters/server layers.
- **Backward Compatibility:** Preserve existing public interfaces and working functionality; provide thin compatibility shims or deprecation notices when refactoring entrypoints (`backend/main.py` -> `sydrel.server.app`).
- **Explicit Error Handling & Logging:** Never use bare `except:` or silently swallow errors. Raise domain-specific exceptions (`UnsafeArtifactError`, `ValueError`, `FileNotFoundError`) and log via Python's `logging` module (never `print()` in library or server code).
- **Truthfulness & Integrity:**
  - Never fabricate or extrapolate test results, coverage numbers, or command outputs.
  - Never introduce fake production functionality, hardcoded demo/mock metrics in production paths, or `return True` remediation stubs.
  - Never suppress CI checks with `|| true` or `|| echo`.
- **Testing:** Add deterministic unit and integration tests under `tests/` for every new behavior, edge case, failure mode, and security boundary.

---

## 4. Security Rules

1. **No Hardcoded Credentials:** Never commit secrets, API keys, tokens, DB passwords, or weak fallback `SECRET_KEY` values. Production server startup must fail fast if `SYDREL_SECRET_KEY` is unset or weak.
2. **No Untrusted `pickle` / `joblib` Deserialization:**
   - Never deserialize `.pkl`, `.pickle`, or `.joblib` files by default.
   - `SafeArtifactLoader` requires explicit opt-in (`allow_unsafe_pickle=True`) and a matching trusted SHA-256 checksum for pickle/joblib artifacts. Never deserialize untrusted artifacts. Preserve verified-byte loading and reject untrusted Skops types.
   - API upload endpoints must reject `.pkl`/`.joblib` uploads and sanitize all filenames against path traversal (`Path(name).name` + `is_relative_to` + bounded streaming size).
3. **Input Validation & Auth:** Validate all external inputs with Pydantic schemas. All mutating and sensitive server endpoints must enforce authentication (`Bearer` JWT or hashed `X-API-Key`) and role checks. Never allow self-registration as `admin`.
4. **Production Remediation Governance:**
   - Separate `sandbox`, `canary`, and `production` execution environments; any environment affecting live production traffic must be treated as `production`.
   - Production model rollback, retraining, deployment, fallback, batch quarantine, and any production state mutation **must** require verifiable human authorization (`RemediationApproval` with approval ID, human approver identity, action, target environment, model name/version, timestamp, expiration, and cryptographic/verifier check). Never trust a caller-supplied `approved=True` boolean alone, and never reuse an approval across unrelated actions, environments, or models.
   - Automatic rollback is permitted **only** inside genuinely isolated test or `sandbox` environments (`affects_live_traffic=False`). If verification fails in `production` or `canary`, stop execution, record the failure, and request explicit human rollback approval.
   - If no trusted authorization mechanism is available, disable live production remediation execution while retaining recommendations (`plan()`) and `dry_run=True`.

---

## 5. Git & Change Management Rules

- **Verify Branch First:** Before modifying any file, verify the active branch (`git branch --show-current`). Work on feature branches (`feat/*`, `fix/*`, `chore/*`, `docs/*`) — **never modify `main` directly**.
- **Preserve History & Functionality:** Never force push, never rewrite Git history (`rebase -i`, `reset --hard`, `amend` pushed commits), and never delete existing working functionality without explicit approval.
- **Explicit Authorization:** Never `git commit` or `git push` without explicit user authorization.
- **Reviewable Scope:** Keep each change focused, atomic, and independently reviewable.

---

## 6. Mandatory Engineering Workflow

For **every** engineering task, follow these steps in order:

1. **Inspect existing implementation** — Read relevant files, tests, and audit findings before proposing changes.
2. **Present an implementation plan** — Outline exact files to create/modify, architectural impact, and verification strategy.
3. **Wait for approval** — Do not implement feature or code changes until the user approves the plan.
4. **Implement the approved changes** — Follow the architecture, quality, and security rules above.
5. **Run relevant tests** — Execute `pytest`, CLI checks, linters/typechecks where installed, and report exact commands and observed outputs (including any unrun checks).
6. **Review the resulting diff** — Inspect `git status` and `git diff` for unintended edits, dead code, secrets, or dependency leaks.
7. **Report remaining risks** — Clearly document known gaps, environment caveats, or follow-up work.
8. **Suggest a conventional commit message** — Use `<type>(<scope>): <description>` (e.g., `feat(policy): add custom threshold rules`, `fix(drift): guard empty reference profiles`, `docs(agents): establish engineering rules`).

---

## 7. Quick Reference Commands

```powershell
# Run unit & CLI/gate tests inside isolated .venv
$env:PYTHONDONTWRITEBYTECODE="1"; .\.venv\Scripts\python.exe -m pytest tests/test_core_engine.py tests/test_policy_diagnosis_remediation.py tests/test_sdk_and_cli.py tests/test_ci_gate_integration.py -v

# Run FastAPI server, security & legacy backend integration tests
$env:PYTHONDONTWRITEBYTECODE="1"; .\.venv\Scripts\python.exe -m pytest tests/test_api.py tests/test_security_and_alerts.py -v
$env:PYTHONPATH="backend"; $env:PYTHONDONTWRITEBYTECODE="1"; .\.venv\Scripts\python.exe -m pytest backend/tests/ -v

# Run CLI locally
.\.venv\Scripts\python.exe -m sydrel.cli --help

# Run frontend checks
Set-Location frontend; npm run typecheck; npm run build; npm test
```
