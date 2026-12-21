# Contributing to Sydrel

Thank you for contributing to Sydrel, The Reliability Layer for AI.

## Getting Started

1. Fork and clone the repository.
2. Create a branch from main.
3. Implement focused changes with tests.
4. Open a pull request for review.

## Development Requirements

- Python 3.11 or 3.12
- Node.js 24 LTS
- Git
- Docker (optional)

## Development Setup

Run from the repository root.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[cli,server,postgres,safe-models,dev]"
.\.venv\Scripts\python.exe -m pip check
```

### Linux and macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[cli,server,postgres,safe-models,dev]"
.venv/bin/python -m pip check
```

Python dependencies are maintained in the root pyproject.toml.

## Start the Backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn sydrel.server.app:create_app --factory --host 127.0.0.1 --port 8001
```

Health endpoint: http://127.0.0.1:8001/health

## Start the Frontend

Open a separate terminal.

```bash
cd frontend
npm ci
npm run dev
```

Dashboard: http://localhost:5173

## Code Quality

Run Python checks from the repository root:

```powershell
.\.venv\Scripts\python.exe -m ruff check src tests
.\.venv\Scripts\python.exe -m ruff format --check src tests
.\.venv\Scripts\python.exe -m pytest tests/ -q
.\.venv\Scripts\python.exe -m pip_audit
```

Run frontend checks from the frontend directory:

```bash
npm run typecheck
npm run test
npm run build
npm audit
```

## Branching Strategy

- main: Stable development branch
- feat/*: New features
- fix/*: Bug fixes
- docs/*: Documentation
- chore/*: Maintenance
- test/*: Testing
- ci/*: Automation

## Commit Convention

Follow Conventional Commits.

Examples:

- feat(core): add reliability check
- fix(server): validate uploaded datasets
- test(policy): cover strict gate failures
- docs: improve installation instructions

## Security Guidelines

- Never commit credentials, API keys or private datasets.
- Never deserialize untrusted pickle or joblib artifacts.
- Prefer prediction telemetry for model monitoring.
- Add regression tests for security fixes.
- Report security vulnerabilities privately.

## Pull Request Process

1. Keep changes focused.
2. Add tests for new behavior.
3. Run relevant quality and security checks.
4. Document breaking changes.
5. Request maintainer review.

## Reporting Issues

Use https://github.com/harshal-paltse/sydrel/issues

Include reproduction steps, expected behavior, actual behavior,
and relevant environment information without sensitive data.
