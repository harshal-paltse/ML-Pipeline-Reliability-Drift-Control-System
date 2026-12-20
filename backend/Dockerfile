FROM python:3.11-slim

WORKDIR /app

# Install Sydrel with optional server + PostgreSQL extras
COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir ".[server,cli,postgres]"

EXPOSE 8000

CMD ["uvicorn", "sydrel.server.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
