# Sydrel Quick Start

The Reliability Layer for AI.

Sydrel helps developers detect data drift, evaluate data quality,
enforce reliability policies and diagnose ML incidents.

## 1. Clone the Repository

```bash
git clone https://github.com/harshal-paltse/sydrel.git
cd sydrel
```

## 2. Install Sydrel

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[cli]"
```

Linux and macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[cli]"
```

## 3. Verify the CLI

```powershell
.\.venv\Scripts\python.exe -m sydrel.cli version
.\.venv\Scripts\python.exe -m sydrel.cli --help
```

## 4. Run a Reliability Check

Prepare a reference CSV and a current CSV containing comparable
feature columns.

```powershell
.\.venv\Scripts\python.exe -m sydrel.cli check current.csv --reference reference.csv
```

Review the reliability score, drift results and policy decision.

## 5. Run a Strict Reliability Gate

```powershell
.\.venv\Scripts\python.exe -m sydrel.cli check current.csv --reference reference.csv --strict
```

Use strict mode when integrating reliability checks into CI/CD.
Inspect the command exit code and policy result.

## 6. Optional Dashboard

Install the server and development dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[cli,server,postgres,safe-models,dev]"
```

Start the backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn sydrel.server.app:create_app --factory --host 127.0.0.1 --port 8001
```

In a separate terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173

Backend health: http://127.0.0.1:8001/health

## 7. Monitor a Model

1. Complete the configured authentication or account setup.
2. Register a model name, version and task type.
3. Upload a reference dataset.
4. Ingest prediction telemetry.
5. Evaluate reliability.
6. Review drift, data quality, policy gates and diagnosis.

Ground-truth labels are required for supervised performance metrics.

## Security

Sydrel does not require uploading a serialized model for
telemetry-based reliability monitoring.

Never load untrusted pickle or joblib artifacts.
Do not expose development servers publicly.

## Troubleshooting

- Connection refused: Verify both servers are running.
- Missing Python module: Check the project virtual environment.
- Frontend dependency errors: Run npm ci.
- CLI errors: Run the CLI with --help.

## Project Status

Sydrel is currently an alpha-stage project.

See README.md and CONTRIBUTING.md for additional information.
