# Build context: repo root (see docker-compose.yml)
FROM node:22-alpine AS tracker
WORKDIR /tracker
COPY tracker/package*.json ./
RUN npm ci
COPY tracker/ ./
RUN npm run build

# Official Playwright image: Chromium and its system libraries are preinstalled under /ms-playwright.
# Keep its tag equal to the playwright version in api/uv.lock.
FROM mcr.microsoft.com/playwright/python:v1.65.3-noble
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
WORKDIR /app/api
# venv at a fixed path, on PATH: later steps and CMD call its binaries directly (no `uv run` re-sync).
ENV UV_PROJECT_ENVIRONMENT=/app/api/.venv UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright PATH="/app/api/.venv/bin:$PATH"
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/bin/python3
# Fail the build, not a request, if the venv's Playwright cannot drive the bundled Chromium
RUN python -c "from playwright.sync_api import sync_playwright as s; p = s().start(); p.chromium.launch().close(); p.stop(); print('chromium ok')"
COPY api/ ./
COPY demo-store/ /app/demo-store/
COPY --from=tracker /tracker/dist/t.js /app/tracker/dist/t.js
ENV DATA_DIR=/data DEMO_STORE_DIR=/app/demo-store TRACKER_JS=/app/tracker/dist/t.js
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
