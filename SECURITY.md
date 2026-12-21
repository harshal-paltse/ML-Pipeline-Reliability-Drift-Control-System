# Security Policy

## Supported Versions

| Version | Status | Notes |
|---|---|---|
| `0.2.x` (`feat/sydrel-core-engine`) | Active stabilization | Core engine, CLI, SDK, and hardened server adapters |
| `< 0.2.0` (legacy `backend/` scripts) | Deprecated | Retained only as compatibility shim; disabled by default |

---

## Reporting a Vulnerability

**Please do NOT open a public GitHub issue for security vulnerabilities.**

Contact the maintainer privately via GitHub Security Advisories (`https://github.com/harshal-paltse/sydrel/security/advisories/new`) or email with:

- Subject: `[SECURITY] Sydrel — <brief description>`
- Description of the vulnerability and affected files/endpoints
- Minimal reproduction steps and potential impact
- Suggested remediation (optional)

---

## Security Controls & Deployment Checklist

1. **Strong JWT Secret (`SYDREL_SECRET_KEY`):** In `SYDREL_ENV=production`, server startup fails fast unless `SYDREL_SECRET_KEY` is at least 32 characters (`python -c "import secrets; print(secrets.token_hex(32))"`). Never commit `.env` or `config/settings.env`.
2. **Explicit Admin Bootstrap (`SYDREL_ADMIN_BOOTSTRAP_TOKEN`):** Public registration (`POST /api/v1/auth/register`) only creates `analyst` accounts and never grants `admin` privileges. Provisioning the initial administrator requires `POST /api/v1/auth/bootstrap-admin` with a strong `>= 12`-character `X-Bootstrap-Token` header guarded by a database lock against race conditions.
3. **Never Deserialize Untrusted Pickles:** `.pkl`, `.pickle`, and `.joblib` uploads are rejected by `sydrel.server`. `SafeArtifactLoader` requires both explicit opt-in (`allow_unsafe_pickle=True`) and a matching SHA-256 checksum from a trusted source before loading pickle/joblib artifacts. A checksum verifies integrity, not safety or authenticity. Never deserialize untrusted pickle/joblib artifacts. Skops artifacts containing untrusted types are rejected. The loader processes the same bytes that were verified and currently reads the entire artifact into memory.
4. **Telemetry-First Data Profiles:** Upload tabular reference datasets as `.parquet`, `.csv`, `.json`, or `.jsonl` (bounded streaming size and path-sanitized under `SYDREL_UPLOAD_DIR`).
5. **Production Remediation Governance:** `RemediationExecutor` treats any environment affecting live traffic as `production` and requires a cryptographically verifiable `RemediationApproval` (scoped to action, environment, model, version, and expiration). Automatic rollback is permitted strictly inside isolated `sandbox` environments (`affects_live_traffic=False`).
6. **SSRF-Hardened Alerting:** `AlertDispatcher` enforces HTTPS webhooks, blocks loopback/private/link-local/cloud-metadata IP ranges, disables HTTP redirects, enforces bounded timeouts, and redacts webhook path/query secrets in logs.
7. **Protected Metrics & RBAC:** Keep `SYDREL_PUBLIC_METRICS=false` so `/metrics` requires authentication. Enforce RBAC (`admin`, `analyst`, `viewer`) and resource ownership; revoke unused `X-API-Key` tokens immediately.
8. **CORS & Transport Security:** Terminate TLS behind a reverse proxy and restrict `CORS_ORIGINS` to trusted frontend origins.
9. **Dependency Auditing:** Regularly run `pip-audit` inside `.venv` and `npm audit --omit=dev` inside `frontend/`.
