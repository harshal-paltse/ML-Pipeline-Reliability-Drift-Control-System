# Security Policy

## Supported Versions
| Version | Status | Notes |
|---|---|---|
| `0.2.x` (`main`) | Active stabilization | Core engine, CLI, SDK, and hardened server adapters |
| `< 0.2.0` (legacy `backend/` scripts) | Deprecated | Retained for compatibility; legacy functionality is not recommended for new deployments |

---

## Reporting a Vulnerability

**Please do NOT open a public GitHub issue for security vulnerabilities.**

Contact the maintainer privately via [GitHub Security Advisories](https://github.com/harshal-paltse/sydrel/security/advisories/new) with:

- Subject: `[SECURITY] Sydrel — <brief description>`

- Description of the vulnerability and affected files/endpoints

- Minimal reproduction steps and potential impact

- Suggested remediation (optional)

Do not include production credentials, API keys, passwords, or other sensitive information in vulnerability reports.

---

## Security Controls & Deployment Checklist

### 1. Strong JWT Secret

In `SYDREL_ENV=production`, server startup requires a strong `SYDREL_SECRET_KEY` of at least 32 characters.

Generate a secure secret using:

```bash

python -c "import secrets; print(secrets.token_hex(32))"

```

Never commit `.env`, `config/settings.env`, or production secrets.

### 2. Explicit Admin Bootstrap

Public registration (`POST /api/v1/auth/register`) only creates `analyst` accounts and never grants `admin` privileges.

Provisioning the initial administrator requires:

- `POST /api/v1/auth/bootstrap-admin`

- A strong `SYDREL_ADMIN_BOOTSTRAP_TOKEN`

- An `X-Bootstrap-Token` header with at least 32 characters

Administrator bootstrap is guarded by a database lock against race conditions.

### 3. Never Deserialize Untrusted Pickles

`.pkl`, `.pickle`, and `.joblib` uploads are rejected by `sydrel.server`.

`SafeArtifactLoader` requires both:

- Explicit opt-in (`allow_unsafe_pickle=True`)

- A matching SHA-256 checksum from a trusted source

A checksum verifies integrity, not safety or authenticity.

Never deserialize untrusted pickle/joblib artifacts.

Skops artifacts containing untrusted types are rejected. The loader processes the same bytes that were verified and currently reads the entire artifact into memory.

### 4. Telemetry-First Data Profiles

Supported reference dataset formats include:

- `.parquet`

- `.csv`

- `.json`

- `.jsonl`

Uploads use bounded streaming size and path sanitization under `SYDREL_UPLOAD_DIR`.

### 5. Production Remediation Governance

Production remediation is designed to require a cryptographically verifiable `RemediationApproval` scoped to:

- Action

- Environment

- Model

- Version

- Expiration

Automatic rollback is intended only for isolated sandbox environments that do not affect live traffic.

Remediation authorization is undergoing security hardening. Do not enable automated production remediation until these controls have been fully validated.

### 6. SSRF-Hardened Alerting

`AlertDispatcher` implements security controls including:

- HTTPS-only webhooks

- Blocking loopback, private, link-local, and cloud-metadata IP ranges

- Disabled HTTP redirects

- Bounded request timeouts

- Redaction of webhook path and query secrets in logs

### 7. Protected Metrics & RBAC

Keep `SYDREL_PUBLIC_METRICS=false` so `/metrics` requires authentication.

Sydrel implements role-based access control:

- `admin`

- `analyst`

- `viewer`

Enforce resource ownership and revoke unused or compromised `X-API-Key` tokens immediately.

### 8. CORS & Transport Security

- Terminate TLS behind a trusted reverse proxy.

- Restrict `CORS_ORIGINS` to trusted frontend origins.

- Never transmit production credentials over unencrypted HTTP.

- Restrict unnecessary public access to backend services and databases.

### 9. Dependency Auditing

Regularly audit Python dependencies inside the project virtual environment:

```bash

python -m pip_audit

```

Audit frontend dependencies inside `frontend/`:

```bash

npm audit --omit=dev

```

Review Dependabot and CodeQL alerts regularly.

A successful dependency audit does not guarantee that the entire application is free of vulnerabilities.

---

## API Key Security Design

### Secure Key Generation

Sydrel generates API keys on the server using:

```python

secrets.token_urlsafe(32)

```

This provides 256 bits of randomness before encoding.

Generated API keys use the `syd_` prefix.

### API Key Storage

API key authentication uses SHA-256 digests for indexed database lookup.

The complete plaintext token is returned during creation and is not persisted by the API key creation endpoint.

A short prefix is retained for identification.

### Cryptographic Rationale

SHA-256 is appropriate for this use case because API keys are cryptographically generated, high-entropy random tokens rather than human-chosen passwords.

User passwords are hashed separately using Argon2.

SHA-256 must not be used as a replacement for a dedicated password-hashing algorithm.

Low-entropy or user-defined API keys must not be introduced without revisiting this security design.

### API Key Protection

- Transmit API keys over TLS.

- Never commit API keys to source control.

- Never expose complete API keys in application logs.

- Revoke compromised or unused API keys immediately.

- Store API keys securely using an appropriate secrets manager.

- Restrict access to credential storage.

### Compatibility

Changes to API key hashing must include a migration strategy to prevent unexpected invalidation of existing credentials.

---

## Security Limitations

Sydrel is currently undergoing alpha-stage stabilization and security hardening.

Security controls, automated tests, dependency audits, and static analysis reduce risk but do not guarantee complete security.

Review deployment configurations and validate security requirements before using Sydrel in production.

---

## Security Responsibility

Security is a continuous engineering responsibility.

Contributors should follow secure coding practices, minimize unnecessary dependencies, add regression tests for security-sensitive changes, and report vulnerabilities responsibly.
