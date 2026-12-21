FROM python:3.11-slim

WORKDIR /app

# Install Sydrel with optional server + PostgreSQL extras
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

RUN python -m pip install --no-cache-dir --upgrade pip
RUN python -m pip install --no-cache-dir --timeout 60 --retries 5 ".[server,cli,postgres]"

EXPOSE 8000

CMD ["uvicorn", "sydrel.server.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
