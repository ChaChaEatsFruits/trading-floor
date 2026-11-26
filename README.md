# Trading Floor

[![CI](https://github.com/ChaChaEatsFruits/trading-floor/actions/workflows/ci.yml/badge.svg)](https://github.com/ChaChaEatsFruits/trading-floor/actions/workflows/ci.yml)

![Trading floor dashboard](docs/dashboard.png)

A live trading floor where you compete against five LLM agents and a rules-based algorithm, each with
$10,000. A FastAPI backend serves a React frontend over REST and one Server-Sent Events stream.

- **Five AI traders.** Warren (value), George (macro), Ray (systematic), Cathie (crypto) and Rakesh (India ETFs)
  are agents on the OpenAI Agents SDK. Each calls MCP servers for its account, market data and notifications,
  and delegates research to a sub-agent with Fetch, Tavily web search and a per-trader memory.
- **Quant, a rules-based trader.** It runs as its own process and trades only through the REST API. It pulls
  hourly candles, buys when the 20-period moving average crosses above the 50 (unless RSI says overbought)
  and sells on the opposite cross.
- **You.** Place market orders from the dashboard with a live cost estimate, and see where you rank.

## Features

- **Orders API with idempotency keys.** `POST /api/orders` takes an `Idempotency-Key` header, the same way
  PayPal's `PayPal-Request-Id` and Stripe's `Idempotency-Key` work:
  - A retry with the same key gets the stored response back instead of trading again.
  - A key reused with a different body is refused.
  - A lock makes two simultaneous double-clicks trade once.
  - Agent accounts can't be traded through the API.
- **A more realistic simulated market.**
  - Each stock follows a shared market curve by its own beta, so stocks move together.
  - Volatility differs by stock: index ETFs move about 0.5% a day, single stocks 1–2.5%.
  - About once a quarter, a stock gaps 3–10% on an earnings day.
  - Every fill pays the spread plus square-root market impact, so big orders fill worse.
  - Prices stay a pure function of ticker and time, so the engine and the API always agree.
- **Candlesticks and indicators.** `GET /api/candles` returns OHLC candles (Massive aggregates, or built from
  the simulator) with SMA 20/50, RSI 14 and Bollinger bands computed in pandas. They're drawn as a
  candlestick chart.
- **Analytics leaderboard.** Return, max drawdown, volatility, win rate and best/worst realised trade for every
  account, sortable by any column.
- **Alerts.** Rules like "Warren is down 5% from his peak", "anyone trades TSLA" or "AAPL goes above $200".
  One background broadcaster builds each snapshot, checks the alerts (each fires once) and feeds every SSE
  connection. Fired alerts show up as toasts.
- **Risk guardrail.** No buy may push a single stock above 25% of the portfolio. The rejection tells the
  trader the largest order that would fit.

## How it works

- `backend/api.py`: REST endpoints, the snapshot broadcaster and the `/api/stream` SSE feed
- `backend/orders.py`: order validation, idempotency keys and the order lock
- `backend/accounts*.py`, `database.py`: account state in SQLite (also served to the agents over MCP)
- `backend/market.py`, `market_simulator.py`: Massive prices when a key is set, otherwise the simulator
- `backend/candles.py`: candles and indicators
- `backend/quant_bot.py`: the Quant trader
- `backend/analytics.py`, `alerts.py`: performance stats and alert rules (pure functions)
- `backend/traders.py`, `trading_floor.py`, `mcp_servers.py`, `tracers.py`: the LLM agents and their run loop
- `frontend/`: React 18 + TypeScript (Vite). Trader panels with uPlot charts, heatmaps and logs, the order
  ticket, the candlestick chart, the leaderboard and alerts. In dev, Vite proxies `/api` to port 8000
  (set `API_URL` to use another).

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/api/traders`, `/api/traders/{name}` | Roster; one trader's value, holdings, trades and history |
| GET | `/api/stream` | SSE: all traders, analytics and recent alerts, pushed on change |
| POST | `/api/orders` | Market order for `you` or `quant` (needs `Idempotency-Key`) |
| GET | `/api/quote/{symbol}` | Price and estimated fill for a side and quantity |
| GET | `/api/candles/{symbol}` | Candles with indicators (`interval` 5m/1h/1d, `limit` 1–500) |
| GET/POST/DELETE | `/api/alerts` | List, create and delete alerts |
| POST | `/api/you/reset` | Reset your account to $10,000 |

Interactive docs are at `http://localhost:8000/docs`.

## Models

All five LLM traders default to `gpt-6-sol`. Set `USE_MANY_MODELS=true` to give each one a different
provider's model (GPT, DeepSeek, Gemini, Grok, GPT); that needs the matching keys in `.env`.

## Setup

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node.js.

```
cp .env.example .env                        # add OPENAI_API_KEY, plus TAVILY_API_KEY for web search
uv sync
cd frontend && npm install && cd ..
uv run -m backend.reset                     # give every trader its strategy (wipes accounts)
```

Run these, each in its own terminal:

```
uv run uvicorn backend.api:app --port 8000  # API (docs at http://localhost:8000/docs)
cd frontend && npm run dev                  # UI at http://localhost:5173
uv run -m backend.trading_floor             # the LLM trading engine
uv run -m backend.quant_bot                 # optional: the Quant trader (QUANT_EVERY_SECONDS, default 300)
```

Optional: `MASSIVE_API_KEY` for real prices, and `PUSHOVER_USER`/`PUSHOVER_TOKEN` for notifications.
`RUN_EVERY_N_MINUTES` (default 60) sets the engine's cadence. The floor skips runs while the market is closed
unless `RUN_EVEN_WHEN_MARKET_IS_CLOSED=true`. The engine loops until stopped, so watch your API usage.

## Run with Docker

Every push to `main` that passes CI publishes an image to GitHub's container registry. To run the
whole floor (API, React app and the Quant bot) on port 8000, with data kept in a volume:

```
docker run -p 8000:8000 -v trading-floor-data:/data ghcr.io/chachaeatsfruits/trading-floor:latest
```

Then open http://localhost:8000. Add `-e RUN_ENGINE=true -e OPENAI_API_KEY=...` (plus `TAVILY_API_KEY`
for research) to run the five LLM agents too; they're off by default because they spend API credits.
Set `RUN_QUANT=false` to turn the Quant bot off.

## Tests and CI/CD

```
uv run pytest                               # backend tests, run against a temp database
cd frontend && npm test                     # frontend: Vitest
```

On every push and pull request, GitHub Actions runs ruff, pytest, Vitest and a type-checked frontend
build. It then builds the Docker image, starts it, and smoke-tests it: the API answers, the React app is
served, and a replayed order returns the same result. On `main`, the tested image is published to
`ghcr.io` as `latest` and as the commit SHA.
