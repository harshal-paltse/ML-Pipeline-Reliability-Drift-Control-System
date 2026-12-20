# Troubleshooting Guide

Common setup, runtime, and environment issues for **Sydrel (`0.2.0`)** and how to resolve them.

---

## 1. Python Package & CLI Issues

### `sydrel: command not found` or `ModuleNotFoundError: No module named 'sydrel'`
- **Cause:** Package is not yet published to PyPI or your virtual environment is inactive.
- **Fix:** Activate `.venv` and install editable with extras:
  ```powershell
  # Windows PowerShell
  .\.venv\Scripts\Activate.ps1
  pip install -e ".[cli,server,safe-models,dev]"
  ```
  ```bash
  # Linux / macOS
  source .venv/bin/activate
  pip install -e ".[cli,server,safe-models,dev]"
  ```

### `CLI dependencies missing. Install with: pip install 'sydrel[cli]'`
- **Cause:** Core `sydrel` was installed without the `cli` extra (`typer`, `rich`, `pyarrow`).
- **Fix:** Run `pip install -e ".[cli]"` inside `.venv`.

### Windows Application Control (WDAC) blocks `hypothesis._native` or `mypy.exe`
- **Symptom:** Running global `pytest` fails on `hypothesis/_native` DLL load, or running `mypy` fails with `DLL load failed ... An Application Control policy has blocked this file`.
- **Fix:**
  - Always use the project `.venv\Scripts\python.exe -m pytest ...` rather than global system Python.
  - On Windows with `coverage`, run line coverage using the pure-Python tracer:
    ```powershell
    $env:COVERAGE_CORE="pytrace"
    .\.venv\Scripts\python.exe -m coverage run --source=src/sydrel -m pytest tests/
    ```
  - Run `mypy` on Linux CI runners (`.github/workflows/ci.yml`).

---

## 2. Backend Server & Auth Issues (`sydrel serve`)

### Server fails to start in production (`SYDREL_SECRET_KEY must be set...`)
- **Cause:** When `SYDREL_ENV=production`, `sydrel.server` refuses to boot with an empty or `< 32`-character signing secret.
- **Fix:** Generate a strong secret in `.env`:
  ```bash
  python -c "import secrets; print(secrets.token_hex(32))"
  ```
  Set `SYDREL_SECRET_KEY=<generated-hex>`.

### `403` on Admin Setup (`Admin bootstrap is disabled: SYDREL_ADMIN_BOOTSTRAP_TOKEN...`)
- **Cause:** `SYDREL_ADMIN_BOOTSTRAP_TOKEN` is unset or shorter than 12 characters, or an admin already exists.
- **Fix:** Set `SYDREL_ADMIN_BOOTSTRAP_TOKEN` (`>= 12` chars) before starting `sydrel serve`, then register the first admin via the login page's **Admin Setup** tab (or `POST /api/v1/auth/bootstrap-admin` with header `X-Bootstrap-Token`). Public self-registration (`/api/v1/auth/register`) always creates an `analyst` account.

### `401` on `GET /metrics`
- **Cause:** `/metrics` requires authentication by default (`SYDREL_PUBLIC_METRICS=false`).
- **Fix:** Send `Authorization: Bearer <jwt>` or `X-API-Key: <key>`, or explicitly opt in via `SYDREL_PUBLIC_METRICS=true` only on private internal networks.

### Port `8000` Already in Use
- **Fix (PowerShell):**
  ```powershell
  netstat -ano | findstr :8000
  taskkill /PID <PID> /F
  ```
  Or pass another port: `sydrel serve --port 8002` (update `frontend/vite.config.ts` proxy or `VITE_API_URL` if developing the UI locally).

### Reference Upload Rejected (`400` or Blocked `.pkl` / `.joblib`)
- **Cause:** `sydrel.server` and the UI intentionally reject binary `.pkl`, `.pickle`, and `.joblib` uploads to prevent arbitrary code execution.
- **Fix:** Export your reference baseline dataset as `.csv`, `.parquet`, `.json`, or `.jsonl`.

---

## 3. Frontend (`frontend/`) & Vite Build Issues

### Frontend Cannot Reach Backend (`ECONNREFUSED` / `Network Error`)
- **Check backend health:**
  ```bash
  curl http://127.0.0.1:8000/health
  # Expected: {"status":"healthy","version":"0.2.0"}
  ```
- **Check Vite dev server & API base URL:** Vite runs on port **`5173`** (`npm run dev`) and proxies `/api` to `http://localhost:8000`. If hosting frontend and API separately, set `VITE_API_URL` and configure `CORS_ORIGINS` (e.g., `http://localhost:5173`) on the backend.

### `ERR_DLOPEN_FAILED` loading `@rollup/rollup-win32-x64-msvc` on Windows
- **Cause:** Windows Application Control policy blocks native `.node` Rollup addons during `vite build` / `vitest`.
- **Fix:** [frontend/package.json](frontend/package.json) already overrides `rollup` to `npm:@rollup/wasm-node@^4.71.1`. Run `cd frontend && npm ci` so the WASM package from `package-lock.json` is installed cleanly without native `.node` execution.

---

## 4. Docker Compose Issues

- Always invoke Compose from the repository root pointing at [`docker/docker-compose.yml`](docker/docker-compose.yml):
  ```bash
  docker compose -f docker/docker-compose.yml up --build
  ```
- Ensure `.env` defines both `POSTGRES_PASSWORD` and `SYDREL_SECRET_KEY` (required variables in `docker/docker-compose.yml`).
