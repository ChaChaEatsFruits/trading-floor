#!/bin/sh
# Container entrypoint: the API always runs; Quant and the LLM engine are opt-in by env var.
#   RUN_QUANT=true   (default) the rules-based Quant trader, talking to the API on localhost
#   RUN_ENGINE=true  (default off) the five LLM agents; needs OPENAI_API_KEY and spends credits
set -e
cd /app

# Every process opens ./accounts.db (MCP servers don't inherit custom env vars), so point
# that path at the volume instead of configuring each process.
mkdir -p /data
ln -sf /data/accounts.db /app/accounts.db

# The API imports the agent module, which builds an OpenAI client at import time. Without a
# real key that client is never used, so a placeholder keeps the API and Quant bot running.
export OPENAI_API_KEY="${OPENAI_API_KEY:-not-set}"

# First run on an empty volume: give every agent its strategy and $10,000.
if [ ! -s /data/accounts.db ]; then
    uv run --no-sync -m backend.reset
fi

if [ "${RUN_ENGINE:-false}" = "true" ]; then
    uv run --no-sync -m backend.trading_floor &
fi

if [ "${RUN_QUANT:-true}" = "true" ]; then
    # Give the API a moment to start; the bot also retries on its own if it isn't up yet.
    (sleep 20 && TRADING_FLOOR_API="http://127.0.0.1:${PORT:-8000}" uv run --no-sync -m backend.quant_bot) &
fi

exec uv run --no-sync uvicorn backend.api:app --host 0.0.0.0 --port "${PORT:-8000}"
