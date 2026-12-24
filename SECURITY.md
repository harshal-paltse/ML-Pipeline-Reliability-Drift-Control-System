# Security Policy

## Supported Versions

| Version | Status | Notes |
|---|---|---|
| `0.2.x` (`main`) | Alpha — Active Stabilization | Core engine, CLI, SDK, and server adapters under active security hardening |
| `< 0.2.0` | Deprecated | Legacy `backend/` functionality retained for compatibility and not recommended for new deployments |

---

## Reporting a Vulnerability

**Please do NOT open a public GitHub issue for security vulnerabilities.**

Report vulnerabilities privately through [GitHub Security Advisories](https://github.com/harshal-paltse/sydrel/security/advisories/new).

Include the following information:

- Subject: `[SECURITY] Sydrel — <brief description>`
- Description of the vulnerability.
- Affected versions, files, or endpoints.
- Minimal reproduction steps.
- Potential security impact.
- Suggested remediation (optional).

Do not include production credentials, API keys, passwords, access tokens, or other sensitive information in vulnerability reports.

---

## Security Controls & Deployment Checklist

### 1. Strong JWT Secret

In `SYDREL_ENV=production`, server startup requires a strong `SYDREL_SECRET_KEY` of at least 32 characters.

Generate a cryptographically secure secret using:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

- Never commit `.env`, `config/settings.env`, or production secrets.
- Store secrets using an appropriate secrets manager.
- Rotate compromised secrets immediately.
- Do not reuse development secrets in production environments.

### 2. Explicit Admin Bootstrap

Public registration (`POST /api/v1/auth/register`) creates `analyst` accounts and does not grant `admin` privileges.

Provisioning the initial administrator requires:

- `POST /api/v1/auth/bootstrap-admin`
- A strong `SYDREL_ADMIN_BOOTSTRAP_TOKEN`
- An `X-Bootstrap-Token` header containing the configured bootstrap token.

The bootstrap token must contain at least 32 characters.

Administrator bootstrap is guarded by a database lock to protect against concurrent initialization requests.

Keep bootstrap credentials confidential.

### 3. Secure Model Artifact Deserialization

`.pkl`, `.pickle`, and `.joblib` uploads are rejected by `sydrel.server`.

The standalone `SafeArtifactLoader` requires both of the following before loading pickle or joblib artifacts:

- Explicit opt-in (`allow_unsafe_pickle=True`).
- A matching SHA-256 checksum obtained from a trusted source.

A checksum verifies artifact integrity, not safety or authenticity.

**Never deserialize untrusted pickle or joblib artifacts.** These formats can execute arbitrary code during deserialization.

Additional protections include:

- Validation of SHA-256 checksum formatting.
- Rejection of mismatched checksums.
- Rejection of unsupported artifact formats.
- Rejection of Skops artifacts containing untrusted types.
- Deserialization of the same bytes that were verified.

The artifact loader currently reads the entire artifact into memory. Applications should enforce appropriate artifact size and resource limits.

Prefer prediction telemetry or supported safer serialization formats whenever possible.

### 4. Telemetry-First Data Profiles

Supported reference dataset formats include:

- `.parquet`
- `.csv`
- `.json`
- `.jsonl`

Server-side upload controls include:

- Bounded streaming upload size.
- File extension validation.
- Server-generated filenames.
- Path containment under `SYDREL_UPLOAD_DIR`.

Restrict access to uploaded datasets and avoid collecting unnecessary sensitive or personally identifiable information.

### 5. Production Remediation Governance

Sydrel v0.2.x Alpha supports remediation planning, dry-run evaluation, and isolated sandbox execution.

#### Authorization Controls

The experimental remediation engine implements the following controls:

- Execution environment downgrades are prohibited through execution overrides.
- Existing live-traffic protections cannot be disabled through execution overrides.
- Production and canary mutations require a trusted authorization mechanism and a valid, scoped `RemediationApproval`.
- Caller-supplied `approved=True` is insufficient authorization.
- Authorization is validated before mutation prechecks in non-sandbox execution.
- Approval consumption is protected against concurrent reuse within a single executor instance.
- Consumed approvals remain consumed when execution fails.

Remediation approvals are scoped to:

- Approval identifier.
- Approver identity.
- Authorized action.
- Target environment.
- Model name.
- Model version.
- Approval timestamp.
- Expiration timestamp.

Authorization requires cryptographic signature verification or a configured trusted authorization verifier. When both mechanisms are configured, both must approve the request.

#### Execution Controls

- Mutation requires explicit application and verification callbacks.
- Empty or failed post-verification cannot report successful execution.
- Notification-only execution does not invoke mutation callbacks.
- Dry-run results do not claim verified execution.
- Callback failures are handled without reporting successful verification.
- Automatic rollback is restricted to environments classified as isolated sandboxes.
- Failed post-verification in production or canary environments requires explicit authorization before rollback.

#### Alpha Limitations

- Approval consumption is tracked in memory within an executor instance.
- Replay protection does not persist across executor instances, process restarts, or distributed workers.
- Audit records are not durable, immutable, or tamper-proof.
- Execution and verification callbacks must be trusted.
- Precheck callbacks must be read-only, including during dry runs.
- Environment classification is not a substitute for actual infrastructure isolation.
- Signed approval metadata alone does not establish that an approver is a genuinely authorized human.
- Callback-based execution is not a security sandbox.

**Live production and canary mutation integrations are not supported for Alpha deployments.**

Do not connect the experimental remediation executor to live production or canary mutation operations during the Alpha release.

The experimental executor can execute authorized callbacks. The Alpha deployment restriction is an operational requirement, not a universal technical execution block.

Production remediation requires durable approval storage, trusted execution boundaries, reliable audit persistence, and additional security validation.

### 6. SSRF-Hardened Alerting

`AlertDispatcher` implements security controls intended to reduce server-side request forgery (SSRF) risks, including:

- HTTPS-only webhooks.
- Blocking loopback, private, link-local, and cloud-metadata IP ranges.
- Disabled HTTP redirects.
- Bounded request timeouts.
- Redaction of webhook path and query secrets in logs.

These controls provide defense in depth and should not be treated as a complete SSRF prevention guarantee.

Production deployments should additionally enforce outbound network restrictions and trusted webhook destinations.

### 7. Protected Metrics & Role-Based Access Control

Keep `SYDREL_PUBLIC_METRICS=false` so that `/metrics` requires authentication.

Sydrel implements role-based access control (RBAC) with the following roles:

- `admin`
- `analyst`
- `viewer`

Deployment recommendations:

- Apply the principle of least privilege.
- Enforce resource ownership.
- Restrict administrative access.
- Review user permissions regularly.
- Revoke unused or compromised `X-API-Key` tokens immediately.

### 8. CORS & Transport Security

- Terminate TLS behind a trusted reverse proxy.
- Restrict `CORS_ORIGINS` to trusted frontend origins.
- Never transmit production credentials over unencrypted HTTP.
- Restrict unnecessary public access to backend services and databases.
- Keep reverse proxies and infrastructure dependencies updated.
- Do not expose internal database ports publicly.

### 9. Dependency Auditing

Regularly audit Python dependencies inside the project virtual environment:

```bash
python -m pip_audit
```

Audit frontend production dependencies inside `frontend/`:

```bash
npm audit --omit=dev
```

Audit the complete frontend dependency tree, including development dependencies:

```bash
npm audit
```

Additional security practices:

- Review Dependabot alerts regularly.
- Review CodeQL security findings.
- Validate dependency updates through automated tests.
- Remove unnecessary and unsupported dependencies.
- Investigate skipped or unauditable packages separately.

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
- Review API key usage and access permissions regularly.

### Compatibility

Changes to API key hashing must include a migration strategy to prevent unexpected invalidation of existing credentials.

---

## Security Testing & Verification

Security-sensitive changes should include appropriate regression tests.

Current security testing covers areas including:

- Authentication and authorization.
- API key generation, storage, and revocation.
- Resource access controls.
- Artifact checksum enforcement.
- Unsafe artifact deserialization prevention.
- Remediation environment downgrade prevention.
- Unauthorized remediation execution prevention.
- Concurrent approval consumption within an executor instance.
- Mandatory remediation verification.
- Callback exception handling.
- Sandbox rollback restrictions.

Automated testing, static analysis, and dependency auditing are complementary security controls.

Passing automated tests does not constitute an independent security audit or security certification.

---

## Security Limitations

Sydrel is currently undergoing Alpha-stage stabilization and security hardening.

The Alpha release is intended for evaluation, development, controlled testing, and reliability monitoring.

Known limitations include:

- Non-persistent remediation approval consumption.
- Non-durable remediation audit records.
- Trusted callback requirements.
- Incomplete validation of distributed production remediation.
- Legacy compatibility components that are not recommended for new deployments.

Security controls, automated tests, dependency audits, and static analysis reduce risk but do not guarantee complete security.

Review deployment configurations, threat models, infrastructure isolation, and organizational security requirements before considering production use.

---

## Security Responsibility

Security is a continuous engineering responsibility.

Contributors and maintainers should:

- Follow secure coding practices.
- Apply the principle of least privilege.
- Minimize unnecessary dependencies.
- Protect credentials and sensitive information.
- Add regression tests for security-sensitive changes.
- Review security findings responsibly.
- Document known limitations accurately.
- Report vulnerabilities through private disclosure channels.

Sydrel aims to improve the reliability and operational safety of machine learning systems without introducing unnecessary security risks.