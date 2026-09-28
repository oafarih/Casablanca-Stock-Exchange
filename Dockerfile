FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

RUN apt-get update && apt-get install -y --no-install-recommends \
        wget gnupg xvfb xauth ca-certificates git && \
    apt-get install -y --only-upgrade tzdata && \
    wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /usr/share/keyrings/google-chrome-keyring.gpg && \
    echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome-keyring.gpg] http://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list && \
    apt-get update && apt-get install -y google-chrome-stable && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY . .

RUN git config --global protocol.version 1 && uv sync --no-dev

ENV PATH="/app/.venv/bin:$PATH"

ENTRYPOINT ["xvfb-run", "-a"]
CMD ["dagster-webserver", "-h", "0.0.0.0", "-p", "3000", "-m", "src.orchestration.definitions"]
