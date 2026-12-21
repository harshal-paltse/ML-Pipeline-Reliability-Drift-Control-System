---
trigger: always_on
description: Sydrel workspace architecture, security, Git, and 8-step workflow guardrails.
---

# Sydrel Workspace Rules

Follow [AGENTS.md](../../AGENTS.md) as the authoritative repository engineering specification. Critical non-negotiable constraints:

1. **Core Isolation:** Never import `fastapi`, `sqlalchemy`, `redis`, `kafka`, `celery`, `react`, or cloud SDKs inside `src/sydrel/{core,quality,drift,performance,health,policy,diagnosis,remediation,sdk,cli}/`. Reuse the core engine from the SDK, CLI, CI gate, and optional server.
2. **Security & Production Authorization:** Never hardcode credentials, never deserialize untrusted `.pkl`/`.joblib` files (`SafeArtifactLoader` requires explicit opt-in and a matching trusted SHA-256 checksum; checksums do not make untrusted artifacts safe), validate all external inputs, and sanitize file paths. Treat any live-traffic environment as `production`; require verifiable `RemediationApproval` (never `approved=True` alone) for all production rollbacks, retraining, deployments, fallbacks, and quarantines, and restrict automatic rollback strictly to isolated `sandbox` environments.
3. **Truthfulness:** Never fabricate test results, introduce mock stubs in production paths, or mask CI failures.
4. **Git Safety:** Always verify the active branch before editing (`feat/sydrel-core-engine` — never `main`). Never force push, rewrite history, delete working features without approval, or commit/push without explicit user authorization.
5. **Mandatory Workflow:** For every engineering task: (1) Inspect -> (2) Present plan -> (3) Wait for approval -> (4) Implement -> (5) Run tests -> (6) Review diff -> (7) Report remaining risks -> (8) Suggest a conventional commit message.
