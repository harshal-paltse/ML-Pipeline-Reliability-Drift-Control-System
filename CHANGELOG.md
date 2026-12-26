# Changelog

All notable changes to **Sydrel — The Reliability Layer for AI** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [0.2.2] — 2026-12-26 (Alpha)

### Fixed

- **Independent critical data-quality enforcement:**
  Reliability gates now fail when a quality report contains a critical
  issue, even if the aggregate failure score is below the configured
  blocking threshold. Existing aggregate scoring, schema validation,
  health scoring and threshold values remain unchanged.

  The new `quality.fail_on_critical` setting defaults to `true`,
  including for existing policies that omit it. This intentionally
  changes the gate outcome for some previously non-blocking batches.

  Set `quality.fail_on_critical` to `false` to explicitly opt out of
  the independent critical-quality check. Existing schema checks,
  aggregate thresholds and enabled custom rules remain enforced.

### Added

- **Critical quality issue metric:**
  Custom rules can evaluate `quality.critical_issue_count`.
  This metric remains available when the built-in critical check
  is explicitly disabled.

### Tests

- Added 14 regression cases covering independent critical-quality
  enforcement, healthy batches, noncritical severities, opt-out,
  custom metrics and policy serialization.
- Updated existing policy-default compatibility expectations.
- Included critical-quality and threshold validation tests in the
  normal GitHub Actions core test selection.

---

## [0.2.1] — 2026-12-24 (Alpha)

### Fixed

- **Mixed-signal remediation planning (SYD-105):**
  When covariate shift is the primary hypothesis and another hypothesis
  contains schema-drift or upstream data-corruption evidence, the
  remediation planner recommends quarantining the affected batch rather
  than retraining on potentially unsuitable data.
  Unrelated hypotheses and hypotheses without evidence do not change
  the existing covariate-shift action.
  Retraining recommendations no longer describe a shift as definitively
  clean without verification.
  Diagnosis ranking, reliability-gate decisions, execution environments,
  approval requirements and executor authorization logic are unchanged.

---

## [0.2.0] — 2026-12-24 (Alpha)

Published on [PyPI](https://pypi.org/project/sydrel/0.2.0/) and as a [GitHub prerelease](https://github.com/harshal-paltse/sydrel/releases/tag/v0.2.0).
Wheel and source distribution checksums were verified against the CI artifacts.
Independent installation from production PyPI and standalone SDK and CLI checks passed.

### Added

- **Evidently Compatibility Verification:**
  Added permanent adapter regression tests and real-runtime verification
  covering numerical, categorical, boolean, nullable, and invalid input
  scenarios.

- **Shared Drift Input Validation:**
  Added reusable input preparation for the optional Evidently adapter
  and legacy monitoring wrapper, including schema checks, valid sample
  requirements, compatible numerical conversion, and input immutability.

- **Dedicated Evidently CI Matrix:**
  Added Python 3.11 and 3.12 compatibility jobs with required runtime
  tests, native fallback regression tests, dependency consistency checks,
  and dependency security auditing. Included the compatibility job in
  deployment eligibility requirements.


- **Standalone Core Reliability Engine (`src/sydrel/`):**
  Infrastructure-independent tabular machine learning reliability engine covering schema validation, data quality checks, statistical drift detection, performance evaluation, calibration metrics, and composite 0–100 reliability scoring.

- **Statistical Drift Detection:**
  Kolmogorov-Smirnov tests, Wasserstein distance, Population Stability Index (PSI), Chi-square tests, Jensen-Shannon divergence, and Benjamini-Hochberg false discovery rate correction.

- **Python SDK (`sydrel.sdk.Monitor`):**
  Developer-facing monitoring interface with structured reliability reports, policy decisions, incident diagnosis, and remediation recommendations.

- **Command-Line Interface (`sydrel.cli`):**
  Typer and Rich-based CLI supporting `version`, `init`, `profile`, `policy-validate`, `check`, `diagnose`, and `serve`.

- **Declarative Reliability Policies (`sydrel.policy`):**
  YAML-based reliability policies, configurable thresholds, custom rules, and PASS/WARN/FAIL reliability gates.

- **Evidence-Based Incident Diagnosis (`sydrel.diagnosis`):**
  Ranked root-cause hypotheses, correlated reliability signals, incident summaries, and remediation recommendations.

- **Governed Remediation Planning (`sydrel.remediation`):**
  Remediation recommendations, dry-run evaluation, environment-aware execution restrictions, scoped authorization, and experimental sandbox execution.

- **Safe Artifact Loading:**
  Explicit unsafe-format opt-in, trusted checksum verification, and restrictions on untrusted Skops artifact types.

- **Reusable GitHub Actions Reliability Gate:**
  Isolated virtual environment installation, versioned package sources, SHA-pinned actions, sanitized report artifacts, and blocking exit codes for reliability failures.

- **Python Packaging (`pyproject.toml`):**
  PEP 621 package metadata and modular optional dependency groups: `cli`, `parquet`, `server`, `postgres`, `evidently`, `safe-models`, `dev`, and `all`.

- **Package Publishing Workflow:**
  Automated package builds, distribution validation, wheel and source distribution installation smoke tests, and manually authorized TestPyPI publishing through trusted publishing.

- **Frontend Test Suite:**
  Vitest and React Testing Library integration tests covering API alignment, role-gated controls, unsafe artifact upload restrictions, and empty/error states.

- **Dependency Management:**
  Dependabot configuration for Python, npm, GitHub Actions, and Docker dependencies.

### Changed

- **Runtime metric evidence validation (SYD-097):**
  Built-in reliability checks and enabled custom rules now reject
  invalid evidence before threshold comparison.
  - Individual feature PSI values must be finite and non-negative.
  - Consumed confidence, accuracy, and ECE must be finite and
    between 0 and 1.
  - Consumed signed accuracy deltas must be finite and between -1 and 1.
  - Enabled custom rules reject non-finite runtime metric values.
  - Invalid evidence produces a structured blocking failure,
    including when the affected rule would otherwise warn.
  - Valid gate decisions, optional missing metrics, policy thresholds,
    and stored report schemas remain unchanged.
  - Unused metrics, unchecked construction, arbitrary object mutations,
    and custom threshold configuration are outside this change.

- **Built-in policy threshold validation (SYD-096):**
  Reliability policy loading now rejects invalid numerical thresholds
  and contradictory warning/failure threshold configurations.
  - Health thresholds must be finite and between 0 and 100.
  - Aggregate drift, quality failure, average confidence, minimum
    accuracy, and calibration error thresholds must be finite and
    between 0 and 1.
  - Maximum accuracy-drop thresholds must be finite; existing signed
    values remain supported.
  - Minimum health and confidence failure thresholds must not exceed
    their corresponding warning thresholds.
  - Maximum aggregate drift and quality warning thresholds must not
    exceed their corresponding failure thresholds.
  - Optional performance threshold values of `null` remain supported.
  - Existing defaults, equal thresholds, numeric string conversion,
    valid boundary values, PSI validation, and custom rules are preserved.
  - **Compatibility:** Previously accepted invalid built-in thresholds
    now raise validation errors during supported policy construction
    and loading. Existing stored policy configurations may require
    correction before their next evaluation.
  - Policy evaluation comparisons, gate decisions for valid policies,
    and historical snapshots remain unchanged.
  - Direct assignment validation, unchecked model-copy operations,
    metric input validation, and custom threshold validation remain
    outside the scope of this change.

- **PSI threshold configuration validation (SYD-095):**
  The built-in feature PSI warning and failure thresholds must
  now be finite, non-negative numbers, with the warning threshold
  less than or equal to the failure threshold.
  - Equal thresholds and zero-valued thresholds remain supported.
  - Default thresholds and valid numeric-string inputs are preserved.
  - Invalid configurations are rejected during supported Python,
    nested policy, YAML, and JSON validation operations.
  - Existing policy comparisons, gate outcomes, custom rules,
    and unrelated configuration behavior remain unchanged for
    valid policies.
  - **Compatibility:** Previously accepted negative, non-finite,
    or incorrectly ordered PSI configurations must be corrected
    before loading. No database migration is required.

- **Missing custom policy metrics (SYD-094):** Enabled custom
  rules now record an unsuccessful evaluation when their configured
  metric is unavailable, instead of silently skipping the rule.
  - Missing metrics retain the configured rule ID, metric, operator,
    threshold, and action, with `actual_value` set to `null`.
  - A missing metric with action `fail` blocks the reliability gate.
  - A missing metric with action `warn` produces a warning, or a
    blocking gate failure when strict warnings are enabled.
  - Disabled rules and available-metric comparisons remain unchanged.
    Available zero-valued metrics continue to be evaluated normally.
  - **Compatibility:** Existing pipelines that previously passed
    because required custom metrics were unavailable may now warn
    or fail. Historical snapshots are not modified.

- **PSI warning threshold enforcement (SYD-093):** The built-in
  `drift.max_psi_warn` rule now enforces the configured
  `drift.max_feature_psi_warn` threshold using the maximum feature PSI.
  - With default thresholds and all other rules passing, PSI above `0.15`
    and at or below `0.30` produces `WARN` (exit code 0), or `FAIL`
    (exit code 1) when strict warnings are enabled.
  - PSI above the configured failure threshold remains a blocking failure.
    Both warning and failure evaluations may be recorded independently.
  - Existing custom rules, PSI aggregation, configuration validation,
    and empty-feature behavior remain unchanged.
  - **Compatibility:** Evaluation and warning counts may increase, and
    previously passing strict-mode pipelines may now fail.
    Historical snapshots are not modified.


- **Accuracy-drop evaluation metadata (SYD-092):**
  Corrected the built-in `performance.max_accuracy_drop` rule
  to report `performance.accuracy_drop` as its metric identifier
  and the evaluated accuracy drop as its actual value.
  Positive values indicate a decline; negative values indicate
  an improvement.
  Consumers filtering the built-in rule by `delta.accuracy`
  must update their filters or use the unchanged rule ID.
  Signed baseline deltas and custom `delta.accuracy` rules
  retain their existing semantics.
  The new identifier is not introduced as a custom-rule metric.
  Gate decisions, thresholds, messages, and exit codes are unchanged.
  Historical snapshots retain their original metadata.

- Migrated the optional Evidently adapter to the modern report API.

- Pinned the optional Evidently dependency to version `0.7.23` and
  its compatible Pandas dependency to version `2.3.3`.

- Retained Evidently as an independent optional dependency group,
  excluded from the mandatory core dependencies and the `all` extra.

- Documented the distinct dataset drift decision rules used by Evidently
  and the native monitoring fallback.

- Updated the legacy monitoring wrapper to identify the evaluation
  engine, decision rule, and fallback reason where applicable.


- **Optional FastAPI Server (`src/sydrel/server/`):**
  Consolidated backend reliability evaluation around the standalone core engine.

- Replaced hardcoded secrets and automatic first-user administrator registration with explicit secret validation and administrator bootstrap.

- Added Argon2 password hashing, PyJWT authentication, API key authentication, resource ownership controls, and role-based access control.

- Migrated `backend/main.py` into a legacy compatibility entrypoint.

- **React Dashboard (`frontend/`):**
  Migrated from Create React App, Ant Design, JavaScript, and Firebase to Vite, React, TypeScript, and Tailwind CSS.

- Aligned frontend API integrations with `/api/v1/*`.

- Removed Firebase dependencies and marked unsupported legacy pages explicitly.

- Updated local backend development configuration to use port `8001`, matching the Vite development proxy.

- Updated frontend container builds to use Node.js 24.

- Consolidated Python dependency management into the root `pyproject.toml`.

- Updated installation scripts and development documentation to use the root project virtual environment.

- Updated Dockerfiles and Compose configuration for the standalone Sydrel server, PostgreSQL, and Nginx-served frontend.

- Added Docker build context exclusions for unnecessary development files, local environments, and common sensitive file patterns.

- Updated documentation to distinguish implemented, experimental, deprecated, unsupported, and planned capabilities.

- Clarified the developer-first product direction, with the standalone Python engine, SDK, CLI, and CI/CD reliability gates as primary interfaces.

### Fixed

- Prevented unavailable or unsuccessful drift evaluations from
  being reported as healthy results.

- Rejected invalid numerical values, non-finite values, insufficient
  valid samples, missing required features, and duplicate feature names.

- Added numerical magnitude validation before floating-point conversion
  to reduce unsafe precision loss for large numerical values.

- Rejected incompatible categorical feature types rather than silently
  converting distinct values into equivalent strings.

- Preserved compatible missing values and excluded the configured target
  column from feature drift evaluation.

- Removed silent feature truncation from the optional drift integration.
  The legacy monitoring wrapper uses native fallback when the optional
  engine's configured feature limit is exceeded.

- Validated Evidently report completeness, supported statistical methods,
  metric consistency, and method-specific drift threshold boundaries.

- Preserved native fallback when optional evaluation is unavailable,
  unsupported, or unsuccessful.


- Corrected local frontend-to-backend API proxy configuration.

- Corrected the PostgreSQL SQLAlchemy connection URL to explicitly select the `psycopg2` driver.

- Improved backend Docker dependency installation and package resolution.

- Removed unnecessary legacy dependency declarations.

- Updated vulnerable minimum dependency versions identified during dependency security auditing.

- Improved package installation consistency across local development, CI, and container environments.

- Corrected remediation result reporting so dry runs do not claim verified execution.

- Prevented empty post-remediation verification results from being treated as successful execution.

- Corrected audit model documentation to avoid claiming immutability for mutable audit records.

- Added `notification_only` to the documented remediation result statuses.

### Security

- **Legacy Prediction Telemetry Isolation:**
  Removed implicit monitored-model creation and inference telemetry persistence from the deprecated prediction compatibility endpoint. Demonstration predictions no longer contaminate monitoring data belonging to existing models or other users. Writer authorization, request validation, response schema, and deterministic scoring are retained. Added multi-user regression coverage.

#### Authentication and Authorization

- Enforced strong JWT signing secret requirements in production environments.

- Added explicit administrator bootstrap using a configured bootstrap token.

- Added database locking to protect administrator bootstrap against concurrent initialization requests.

- Ensured public registration creates analyst accounts rather than administrator accounts.

- Implemented Argon2 password hashing.

- Documented the use of SHA-256 digests for server-generated, high-entropy API keys.

- Added regression tests covering API key generation, storage, authentication, revocation, and inactive account restrictions.

- Removed unnecessary API key prefix logging from authentication-related code.

#### Artifact Security

- Blocked `.pkl`, `.pickle`, and `.joblib` uploads through the server API.

- Enforced mandatory trusted SHA-256 checksums alongside explicit opt-in for local pickle and joblib loading.

- Added checksum format validation and constant-time digest comparison.

- Ensured artifact deserialization processes the same bytes that were verified.

- Rejected Skops artifacts containing untrusted types.

- Added artifact security regression tests.

- Documented that checksums verify integrity, not safety or authenticity.

- Documented the current memory requirements of artifact loading.

#### Input and Upload Security

- Separated YAML policy text parsing from filesystem-based policy loading.

- Reduced uncontrolled filesystem path risks in server policy parsing.

- Added server-generated upload filenames and file extension restrictions.

- Enforced upload path containment within configured storage directories.

- Retained bounded streaming upload size controls.

#### Remediation Authorization and Execution

- Prevented execution environment downgrades through caller-supplied overrides.

- Prevented existing live-traffic protections from being disabled through execution overrides.

- Required trusted authorization and valid, scoped `RemediationApproval` records for non-sandbox mutations.

- Ensured caller-supplied boolean approval is insufficient authorization.

- Validated authorization before non-sandbox mutation prechecks.

- Required explicit application and verification callbacks for mutation execution.

- Prevented notification-only execution from invoking mutation callbacks.

- Prevented empty or failed post-verification from reporting successful execution.

- Added thread-safe approval consumption tracking within individual executor instances.

- Prevented concurrent reuse of consumed approvals within the same executor instance.

- Retained consumed approval identifiers after failed execution attempts.

- Added defensive handling of authorization, precheck, application, verification, and rollback callback exceptions.

- Restricted automatic rollback to environments classified as isolated sandboxes.

- Required additional authorization before production or canary rollback operations.

- Corrected dry-run results to avoid claiming verified execution.

- Added regression tests covering environment downgrade attempts, authorization failures, missing callbacks, concurrent approval reuse, verification failures, notification-only execution, and callback exceptions.

#### Webhook and Network Security

- Hardened webhook destination validation to reduce server-side request forgery (SSRF) risks.

- Restricted private, loopback, link-local, and cloud-metadata IP destinations.

- Disabled HTTP redirects during webhook dispatch.

- Added bounded request timeouts and webhook secret redaction.

- Restricted Docker Compose backend and frontend port bindings to localhost.

- Removed direct PostgreSQL host port exposure from the supplied Compose configuration.

#### Dependency and CI/CD Security

- Updated minimum supported dependency versions based on vulnerability audit findings.

- Added automated dependency vulnerability auditing.

- Configured Dependabot for supported dependency ecosystems.

- Hardened GitHub Actions permissions using least-privilege principles.

- Pinned third-party GitHub Actions to commit SHAs.

- Replaced unsafe GitHub Actions input interpolation with environment variable handling.

- Added package artifact validation and installation smoke tests before publishing.

- Configured trusted publishing for the TestPyPI workflow.

### Deprecated

- The legacy `/api/v1/predictions/predict` endpoint remains available as an authenticated demonstration-only compatibility interface. It no longer persists inference telemetry or automatically creates monitored models. Use `/api/v1/telemetry/ingest` for supported monitoring workflows. Demonstration scoring is not intended for real-world credit decisions.

- Legacy standalone `backend/` implementations superseded by `src/sydrel/server/`.

- Legacy installation instructions and dependency management patterns.

Deprecated functionality is not recommended for new deployments.

### Removed

- Removed obsolete, unmounted legacy backend modules: `backend/auth.py`, `backend/pipeline_routes.py`, and `backend/pipeline_analyzer.py`. Supported authentication, reliability evaluation, and diagnosis remain available through the standalone Sydrel server.

- Legacy `backend/requirements.txt` dependency manifest.

- Obsolete demo model upload script.

- Firebase authentication dependencies from the frontend.

- Outdated Create React App development instructions.

- Automatic first-user administrator registration.

- Arbitrary pickle and joblib uploads through the server API.

### Documentation

- Updated `README.md` with current architecture, installation instructions, SDK and CLI examples, CI/CD integration, Docker configuration, and product roadmap.

- Updated `SECURITY.md` with authentication controls, API key security rationale, artifact loading restrictions, remediation governance, and Alpha limitations.

- Updated contribution and quick-start documentation.

- Archived obsolete legacy implementation documentation.

- Clarified that reliability scores do not represent predictive accuracy.

- Clarified that incident diagnosis produces evidence-based hypotheses rather than guaranteed causal explanations.

- Documented that successful automated testing and dependency auditing do not constitute independent security certification.

### Known Limitations

Sydrel v0.2.0 is undergoing Alpha-stage stabilization.

- Live production and canary mutation integrations are not supported during Alpha.

- Remediation approval consumption is tracked in memory within individual executor instances.

- Approval replay protection does not persist across executor instances, process restarts, or distributed workers.

- Remediation audit records are not durable, immutable, or tamper-proof.

- Execution and verification callbacks must be trusted.

- Dry-run precheck callbacks must be read-only.

- Environment classification is not a substitute for infrastructure isolation.

- The experimental remediation executor can execute authorized callbacks. Alpha deployment restrictions are operational requirements, not universal technical execution blocks.

- The optional Evidently adapter requires additional compatibility validation.

- Remaining legacy compatibility functionality requires further cleanup.

- Previously persisted demonstration telemetry is not automatically removed or repaired by the legacy prediction isolation fix.

- Distributed execution, high-throughput workloads, and enterprise-scale deployments have not been fully validated.

- Additional end-to-end functional and database persistence validation is required.

See [SECURITY.md](SECURITY.md) for the complete security policy and deployment limitations.

---

## Pre-Refactor Legacy History (`1.0.0` – `1.3.0`)

The following historical entries describe the original pre-core-refactor machine learning monitoring prototype, including the Create React App frontend, Firebase configuration, and legacy `backend/` modules.

These historical prototype versions are separate from the current Sydrel package versioning.

### [1.3.0] — 2024-07-08 (Legacy Prototype)

- Removed tracked `config/settings.env`, `backend/error.log`, `.vscode/`, and stray folders.
- Parameterized Firebase configuration, which was later removed during the `0.2.0` refactor.

### [1.2.0] — 2024-07-07 (Legacy Prototype)

- Added legacy `backend/tests/test_monitoring.py`.
- Updated scheduler logging.
- Added PostgreSQL password parameterization to Docker Compose.

### [1.1.0] — 2024-07-01 (Legacy Prototype)

- Added initial `CONTRIBUTING.md`.
- Added `SECURITY.md`.
- Added `.env.example`.
- Added the MIT License.
- Added legacy `backend/tests/test_predictions.py`.

### [1.0.0] — 2024-06-01 (Legacy Prototype)

- Initial repository upload.
- FastAPI backend and React dashboard prototype for credit-scoring drift detection and alerts.

---

**Sydrel — The Reliability Layer for AI.**