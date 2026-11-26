# The whole trading floor as one image: FastAPI serves the built React app and the API,
# and the start script can also run the Quant bot and the LLM engine next to it.

# 1. Build the React frontend.
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. Python runtime. Node and git are here because the LLM engine starts some MCP servers
#    with npx and installs one from git; the API and Quant bot don't need them.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm git curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ backend/
COPY --from=frontend /frontend/dist frontend/dist
COPY docker/start.sh /start.sh
RUN chmod +x /start.sh

# Accounts, logs, alerts and idempotency keys live in /data; mount a volume to keep them.
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
    CMD curl -fs http://127.0.0.1:8000/api/traders > /dev/null || exit 1

CMD ["/start.sh"]
