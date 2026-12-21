# Changelog

All notable changes to **Sydrel — The Reliability Layer for AI** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [0.2.0] — Unreleased (`feat/sydrel-core-engine`)

### Added
- **Standalone Core Reliability Engine (`src/sydrel/`):** Zero-infrastructure tabular ML reliability package covering schema & quality validation (`quality`), statistical drift detection (`drift`: KS, Wasserstein, PSI, Chi-square, Jensen-Shannon with Benjamini-Hochberg FDR correction), labeled/unlabeled performance & calibration scoring (`performance`), and composite 0–100 health scoring (`health`).
- **Python SDK & CLI (`sydrel.sdk.Monitor`, `sydrel.cli`):** Developer-facing `Monitor` facade and Typer + Rich CLI (`version`, `init`, `profile`, `policy-validate`, `check`, `diagnose`, `serve`).
- **Policy, Diagnosis & Governed Remediation (`sydrel.policy`, `sydrel.diagnosis`, `sydrel.remediation`):** Declarative YAML `ReliabilityPolicy`, ranked `DiagnosisHypothesis` correlation, environment-separated `RemediationExecutor` (`sandbox`, `canary`, `production`), verifiable `RemediationApproval`, and `SafeArtifactLoader` blocking unsafe `.pkl`/`.joblib` deserialization by default.
- **Reusable GitHub Actions Reliability Gate (`.github/actions/sydrel-gate/`, `docs/ci-integration.md`):** Isolated virtualenv CLI installation with verified versioned sources (`action-checkout`, pinned `git:<sha>`, `pypi:<version>`, `wheel:<path>`), SHA-pinned upstream actions, sanitized report artifact uploads, and blocking exit codes for deployment gates.
- **Packaging (`pyproject.toml`):** PEP 621 package metadata with modular optional extras (`cli`, `parquet`, `server`, `postgres`, `evidently`, `safe-models`, `dev`, `all`).
- **Frontend Test Suite (`frontend/src/test/`):** Added Vitest + React Testing Library integration tests validating OpenAPI alignment, role-gated controls, `.pkl` upload blocking, and empty/error states.

### Changed
- **Optional FastAPI Server (`src/sydrel/server/`):** Consolidated backend routes onto core engine evaluation, replaced hardcoded secrets and first-user auto-admin registration with `SYDREL_SECRET_KEY` fail-fast validation and locked `X-Bootstrap-Token` admin bootstrap, added Argon2 password hashing, PyJWT, and ownership/RBAC enforcement, and migrated `backend/main.py` into a compatibility shim.
- **React + Vite Dashboard (`frontend/`):** Migrated from Create React App + Ant Design + JavaScript + Firebase to Vite + React 18 + TypeScript + Tailwind CSS, aligned all endpoints with `/api/v1/*`, removed Firebase dependencies, and marked removed legacy pages (`/predict`, `/analytics`, `/compare`) explicitly as unsupported.
- **Docker & CI (`.github/workflows/ci.yml`, `docker/docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`):** Updated Compose/Dockerfiles for `sydrel.server`, PostgreSQL, and Nginx-served Vite frontend (`8000` backend, `5173` frontend), hardened least-privilege GitHub Actions permissions, and switched frontend builds to `npm ci`.

### Security
- Hardened `src/sydrel/adapters/alerts.py` with webhook URL scheme/host/port/IP SSRF blocking, disabled redirects, and log secret redaction.
- Blocked `.pkl`/`.joblib` model uploads in `sydrel.server` and `ModelUploadPage.tsx`.
- Enforced mandatory trusted SHA-256 checksums alongside explicit opt-in for local pickle/joblib loading. Added checksum format validation, constant-time digest comparison, verified-byte deserialization, and artifact security regression tests.
- Fixed GitHub Actions raw input interpolation (`${{ inputs.* }}` moved to `env:`) and pinned all third-party actions to commit SHAs.

---

## Pre-Refactor Legacy History (`1.0.0` – `1.3.0`)

Historical entries below describe the original pre-core-refactor ML monitoring prototype (CRA frontend, Firebase config, and legacy `backend/` modules prior to `src/sydrel/` consolidation).

### [1.3.0] — 2024-07-08 (Legacy Prototype)
- Removed tracked `config/settings.env`, `backend/error.log`, `.vscode/`, and stray folders; parameterized Firebase config (later removed completely in `0.2.0`).

### [1.2.0] — 2024-07-07 (Legacy Prototype)
- Added legacy `backend/tests/test_monitoring.py`, scheduler logging updates, and `docker/docker-compose.yml` PostgreSQL password parameterization.

### [1.1.0] — 2024-07-01 (Legacy Prototype)
- Added initial `CONTRIBUTING.md`, `SECURITY.md`, `.env.example`, MIT License, and legacy `backend/tests/test_predictions.py`.

### [1.0.0] — 2024-06-01 (Legacy Prototype)
- Initial repository upload: FastAPI backend + React dashboard prototype for credit-scoring drift and alerts.
