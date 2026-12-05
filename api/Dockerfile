# Build context: repo root (see docker-compose.yml)
FROM node:22-alpine AS tracker
WORKDIR /tracker
COPY tracker/package*.json ./
RUN npm ci
COPY tracker/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
WORKDIR /app/api
# venv at a fixed path, on PATH: later steps and CMD call its binaries directly (no `uv run` re-sync)
ENV UV_PROJECT_ENVIRONMENT=/app/api/.venv UV_LINK_MODE=copy PATH="/app/api/.venv/bin:$PATH"
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
RUN python -m playwright install --with-deps chromium
COPY api/ ./
COPY demo-store/ /app/demo-store/
COPY --from=tracker /tracker/dist/t.js /app/tracker/dist/t.js
ENV DATA_DIR=/data DEMO_STORE_DIR=/app/demo-store TRACKER_JS=/app/tracker/dist/t.js
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
