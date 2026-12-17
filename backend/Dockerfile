FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git && \
    apt-get install -y --only-upgrade tzdata && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

COPY backend/ .

RUN git config --global protocol.version 1 && uv sync --no-dev

ENV PATH="/app/backend/.venv/bin:$PATH"

CMD ["dagster-webserver", "-h", "0.0.0.0", "-p", "3000", "-m", "app.orchestration.definitions"]
