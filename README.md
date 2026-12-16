<p align="center">
  <img src="./assets/sydrel-logo.png" alt="Sydrel" width="500" />
</p>
<h3 align="center">The Reliability Layer for AI.</h3>
<p align="center">Open-source ML reliability infrastructure for model observability, drift detection, performance monitoring, and alerting.</p>

<p align="center">
  <a href="https://github.com/harshal-paltse/ML-pipeline-Reliability-drift-control-system/actions/workflows/ci.yml"><img src="https://github.com/harshal-paltse/ML-pipeline-Reliability-drift-control-system/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0D7377" alt="MIT" /></a>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-18-20232A?logo=react" alt="React" />
</p>
<p align="center"><a href="#quick-start">Quick Start</a> · <a href="#features">Features</a> · <a href="#architecture">Architecture</a> · <a href="#api-reference">API</a> · <a href="#roadmap">Roadmap</a> · <a href="#contributing">Contributing</a></p>

## Overview

Machine learning models can fail silently. Sydrel helps engineering teams identify changes in input distributions, prediction confidence and model performance through a unified, self-hostable monitoring platform.

## Features

| Capability | Description |
|---|---|
| Drift detection | Statistical analysis with Evidently AI |
| Performance monitoring | Accuracy, precision, recall and F1 when ground truth is available |
| Confidence monitoring | Early warning signals from prediction confidence |
| Model health | Composite 0–100 score and issue diagnosis |
| Prediction API | Single, batch and manual predictions |
| Alerting | Severity-based alerts and Slack/email notifications |
| Model management | Upload trusted `.pkl` and `.joblib` artifacts and datasets |
| Dashboard | React and Recharts monitoring interface |
| Authentication | JWT and API key support |
| Deployment | Docker Compose with PostgreSQL, Redis and Kafka |
| CI | GitHub Actions lint, test and security audit configuration |

## Architecture

```mermaid
flowchart TB
    UI[React Dashboard] --> API[FastAPI REST API]
    API --> MS[Model Service]
    API --> DD[Drift Detector]
    API --> PM[Performance Monitor]
    DD --> HM[Health Monitor]
    PM --> HM
    HM --> AM[Alert Manager]
    AM --> N[Slack / Email]
    MS --> DB[(PostgreSQL)]
    PM --> DB
    API -.-> R[(Redis)]
    API -.-> K[Kafka]
    DD --> P[Parquet Datasets]
```

Redis and Kafka integration coverage remains subject to validation. Drift and confidence changes do not establish accuracy degradation without ground-truth evaluation.

## Quick Start

Requires Python 3.11+, Node.js 18+, and Git.

```bash
git clone https://github.com/harshal-paltse/ML-pipeline-Reliability-drift-control-system.git
cd ML-pipeline-Reliability-drift-control-system
```

### Backend

```bash
cd backend
python -m venv venv
```

Activate on Linux/macOS with `source venv/bin/activate`, or Windows PowerShell with `.\venv\Scripts\Activate.ps1`.

```bash
pip install -r requirements.txt
cp ../.env.example .env
```

On PowerShell use `Copy-Item ../.env.example .env`. Configure a secure `SECRET_KEY` and other required variables.

```bash
uvicorn main:app --reload --port 8001
```

### Frontend

From the repository root in a separate terminal:

```bash
cd frontend
npm install
npm start
```

## Docker Setup

From the repository root, copy `.env.example` to `.env` and configure it before starting.

```bash
docker compose -f docker/docker-compose.yml up --build
```

Stop services with `docker compose -f docker/docker-compose.yml down`.

| Service | Address |
|---|---|
| Dashboard | http://localhost:3000 |
| API | http://localhost:8001 |
| Swagger | http://localhost:8001/docs |
| PostgreSQL | localhost:5432 |
| Redis | localhost:6379 |
| Kafka | localhost:9092 |

## Usage

Upload a trusted model and reference dataset, generate predictions, collect inference records, run monitoring checks and review health scores and alerts.

## API Reference

Interactive documentation: http://localhost:8001/docs

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/predictions/predict` | Single prediction |
| POST | `/api/v1/predictions/batch` | Batch prediction |
| POST | `/api/v1/predictions/manual` | Manual prediction |
| GET | `/api/v1/monitoring/drift` | Drift metrics |
| GET | `/api/v1/monitoring/performance/{model_id}` | Performance metrics |
| GET | `/api/v1/monitoring/check` | Monitoring check |
| GET | `/api/v1/health/score` | Health score |
| GET | `/api/v1/health/status` | System status |
| GET | `/api/v1/alerts/` | List alerts |
| POST | `/api/v1/alerts/{id}/resolve` | Resolve alert |
| GET | `/api/v1/alerts/summary` | Alert summary |

## Project Structure

```text
.
├── .github/workflows/ci.yml
├── assets/sydrel-logo.png
├── backend/
│   ├── api/
│   ├── alerts/
│   ├── database/
│   ├── models/
│   ├── monitoring/
│   ├── services/
│   ├── auth.py
│   ├── main.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── public/
│   └── src/
├── docker/docker-compose.yml
├── data/
│   ├── training/
│   └── inference/
├── config/settings.env
├── .env.example
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

## Environment Variables

See [`.env.example`](.env.example).

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./ml_monitoring.db` | Database URL |
| `SECRET_KEY` | Required | JWT signing secret |
| `REACT_APP_API_URL` | `http://localhost:8001` | Backend URL |
| `SLACK_WEBHOOK_URL` | Optional | Slack webhook |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis URL |

## Roadmap

- [ ] Python SDK and CLI
- [ ] External inference ingestion and framework-independent integrations
- [ ] Feature schema validation and failure detection
- [ ] Ground-truth feedback ingestion and advanced root-cause analysis
- [ ] Prometheus, Grafana, OpenTelemetry and MLflow integrations
- [ ] CI/CD quality gates and rollback integrations
- [ ] Multi-project workspaces and managed cloud deployment

## Project Status

Sydrel is an early-stage open-source project. Security hardening, scalability, testing and production readiness remain ongoing priorities. Roadmap items are proposed capabilities, not released features.

## Security

Use strong secrets, HTTPS, restricted infrastructure access and trusted model artifacts. Never commit credentials. Pickle and Joblib files can execute arbitrary code during deserialization; never load untrusted artifacts. Report vulnerabilities privately to the maintainer.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), fork the repository, create a feature branch, run relevant tests, and submit a pull request using conventional commits.

- [Issues](https://github.com/harshal-paltse/ML-pipeline-Reliability-drift-control-system/issues)
- [Pull requests](https://github.com/harshal-paltse/ML-pipeline-Reliability-drift-control-system/pulls)

## License

[MIT License](LICENSE).

## Maintainer

[Harshal Paltse](https://github.com/harshal-paltse) and open-source contributors.

<p align="center"><strong>Reliability is not optional.</strong></p>
