# Trading Floor v2: you vs the agents, on a React frontend

Date: 2026-11-26. Status: draft for Aadi's approval.

## Why

Aadi is sending his resume for the PayPal SWE intern role tomorrow (2026-11-27). PayPal's listing asks for React, REST/web services, SQL, testing and debugging. Today Trading Floor is a dashboard you watch: five AI agents trade, and a read-only FastAPI API plus a vanilla TypeScript frontend display it. The backend only passes data along. The goal is a real full-stack app: a React frontend and a backend that accepts actions, enforces rules and holds state, with something solid for each interview question ("how do you stop a double-click from trading twice?").

Success: every milestone below is built, tested, green in CI and pushed today, and each one maps to an honest resume bullet.

## Goals (build order; each milestone is tested and pushed before the next starts)

1. **M1 Market simulator realism** (backend only)
2. **M2 React port** of the existing dashboard, same look and features
3. **M3 You vs the agents (A):** a human account that trades through a write API
4. **M3b Quant bot + candlesticks:** a sixth, rule-based (non-LLM) trader that reads candles, computes technical indicators and places orders through the same REST API
5. **M4 Performance analytics (C)**
6. **M5 Alerts (B)**
6. Stretch, only if time is left: limit orders

## Non-goals

Logins or multiple human users, deployment or Docker, a Postgres migration, changing the agents' prompts or models, limit orders (unless stretch).

## Anti-goals (a failure even if it "works")

- The agent engine (`backend/trading_floor.py`) stops running or needs changes to run.
- The dashboard looks or feels worse than today after the React port.
- Anything goes on the resume that isn't built and pushed.
- CI goes red on `main`.

## Constraints

- **Today only.** Stop at any milestone boundary and the repo is still finished.
- **Two processes share `accounts.db`:** the engine (agents trade via MCP → `Account`) and the API. Each account is one JSON blob in the `accounts` table, rewritten whole on every trade.
- **Prices must stay a pure function of (ticker, time)** in the simulator. That is how the engine and the API agree on prices without sharing state.
- **One API process** (single uvicorn worker). In-process locks are therefore enough; this is stated as a shortcut in code.
- With `MASSIVE_API_KEY` set, live prices are used when available and the simulator is the fallback. Simulator changes affect simulated prices only; slippage affects every fill.

## Approaches considered

- **Frontend:** (picked) **Vite + React + TypeScript in the existing `frontend/` folder**, reusing `styles.css` and class names so it looks the same, and keeping uPlot inside a React component. Rejected: Next.js (it would add a second server next to FastAPI and SSR the app doesn't need); React only for the new parts (a half-migration reads worse than either).
- **Feature scope:** Aadi chose A + B + C plus simulator upgrades; build order above.
- **Order fills:** Aadi chose **instant fills at market price plus slippage**. Limit orders are the stretch goal.
- **Simulation realism:** (picked) keep the price curve pure and add realism through correlation, per-stock volatility, earnings gaps and fill-side slippage. Rejected: a stateful price process or order book driving prices (it breaks the two-process price agreement).

## Design

### M1 Market simulator (`backend/market_simulator.py`, `backend/accounts.py`)

- **Market factor:** each ticker gets a hash-derived beta in roughly [0.5, 1.5]. Price movement = beta × a shared market curve + the ticker's own curve, so stocks move together.
- **Per-stock volatility:** the swing is hash-derived per ticker in a range (about 0.15–0.6) instead of a flat 0.4. Broad index ETFs (VTI, VOO, SPY, VXUS, QQQ, IWM, BND, AGG and similar; the builder picks the list) are pinned low.
- **Earnings gaps:** each ticker has hash-chosen jump days (about one per quarter) with a ±3–10% gap that persists from that day on. Cumulative jumps must stay cheap: cache per (ticker, day). Bound: a dashboard snapshot stays well under 100 ms of simulator time.
- **Slippage on every fill** (agents and human, live or simulated): fill = price × (1 ± (SPREAD + k × √(order notional / daily dollar volume)))), capped (about 5%). Daily dollar volume is hash-derived per ticker, high for ETFs. The recorded transaction price is the fill price.
- **Tests:** same inputs give the same price; ETFs are less volatile than a high-volatility ticker over a sample; returns of two tickers are positively correlated over a sample; a jump day exists in a year; a bigger order gets a worse fill; the cap holds.

### M2 React port (`frontend/`)

- Add `react`, `react-dom` and `@vitejs/plugin-react`; `main.tsx` mounts `<App/>`.
- Components: `App`, `Sidebar` (market badge, returns leaderboard, theme toggle), `TraderPanel`, `PortfolioChart` (uPlot in a ref; create on mount, destroy on unmount), `Heatmap`, `ActivityLog`, `Transactions`.
- `useLiveSnapshot()` hook wraps the existing `EventSource('/api/stream')`.
- Plain `useState`/`useReducer` with no state library. Same CSS and class names, so the visual result matches today.
- Tests: Vitest for pure frontend logic (returns calculation, order-form validation). CI's `npm run build` keeps type-checking.
- Parity check: run the app and compare against today's dashboard.

### M3 You vs the agents (`backend/api.py`, new `backend/orders.py`, `backend/database.py`)

- **Human account:** name `you` (shown as "You"), $10,000, created on first use through the existing `Account.get`. Added to the API roster with `"human": true`, so it shows up in `/api/traders`, the stream and the leaderboard. The engine's five-trader list is untouched.
- **`GET /api/quote/{symbol}?side=&quantity=`:** current price and the estimated fill including slippage, so the form can show the cost before you submit.
- **`POST /api/orders`:** body `{symbol, side: "buy"|"sell", quantity}`, validated with Pydantic (symbol `^[A-Z.]{1,10}$`, quantity 1–10,000). An `Idempotency-Key` header is required (400 without it). It runs through `Account.buy_shares`/`sell_shares`, so the 25% limit, balance and holdings rules are identical to the agents'.
  - Business-rule failures (`ValueError`) → 422 with the message.
  - Success → 201 with `{order_id, symbol, side, quantity, fill_price, notional, balance}`.
- **Idempotency:** a new SQLite table `idempotency_keys(key PRIMARY KEY, request_hash, status_code, response_json, created_at)`.
  - Same key and same body → replay the stored response (2xx and 422 are stored; 5xx are not).
  - Same key with a different body → 422.
- **Concurrency:** a module-level lock around check-key → execute → store-response in the API process (shortcut comment: single worker; move to a DB-level guard for multiple workers).
- **`POST /api/you/reset`:** resets your account to $10K.
- **Frontend:** a "You" panel shown first, with an order form (symbol, buy/sell, quantity, live estimated cost from the quote endpoint). The submit button is disabled while sending. One idempotency key per order attempt, reused on retry.
- **Tests:** buy success; insufficient funds → 422; replay with the same key → same response and only one trade; same key with a different body → 422; missing key → 400; two concurrent submits with the same key → exactly one trade.

### M3b Quant bot + candlesticks (new `backend/candles.py`, `backend/quant_bot.py`)

Idea from a reel Aadi shared: an algorithmic trader that pulls market candlesticks, computes technical indicators and executes rule-based orders via an API. It's built here as the floor's sixth trader, so the LLM agents compete with a classic algo.

- **`GET /api/candles/{symbol}?interval=5m|1h|1d&limit=`:** OHLC candles. In simulator mode, built by sampling the (pure) simulator price within each interval: open is the first sample, close the last, high and low the extremes. With a Massive key, try Massive aggregates first and fall back to the simulator, the same way prices already do.
- **Indicators with pandas** (already a dependency), as pure functions in `candles.py`: SMA 20/50, RSI 14, Bollinger bands 20/2σ.
- **Strategy:** a 20/50 SMA crossover, filtered by RSI (no buying when RSI > 70, no selling when RSI < 30). It sizes each position to stay under the 25% cap and trades a fixed watchlist. Constants are left to the builder.
- **Execution via the API:** `quant_bot.py` is its own small process that calls `GET /api/candles` and `POST /api/orders` over HTTP with httpx. Each order gets a fresh `Idempotency-Key`, and retries on timeouts and 5xx reuse that same key. This is the real-world reason idempotency keys exist. It handles 422 rejections by logging and moving on, and backs off when the API is down.
- **Orders API scope change:** `POST /api/orders` takes an `account` field limited to `you` and `quant`. Agent accounts remain unwritable by the API. `quant` is in the roster as "Quant" with `"human": false, "algo": true`. It shows on the leaderboard and in analytics, and logs its decisions (the indicator values behind each trade) into the activity log.
- **Frontend:** a candlestick chart for any symbol, with SMA and Bollinger overlays, opened from the order form or from a holding.
- **Tests:** indicator values on a hand-made series; the crossover signal fires on the right candle; candle OHLC invariants (low ≤ open/close ≤ high); a bot retry reuses its key and causes exactly one trade (against a TestClient).
- **Run:** a fourth terminal, `uv run -m backend.quant_bot`, documented in the README.

### M4 Analytics (new `backend/analytics.py`)

- Pure functions per account: total return %, max drawdown % (from `portfolio_value_time_series`), volatility (stdev of step returns), trade count, win rate (sells above the average cost at that point) and best/worst trade.
- Sent inside the stream snapshot under `analytics`, so there's still one connection.
- Frontend: a sortable leaderboard table view.
- Unit tests on hand-made series and transactions.

### M5 Alerts (`backend/alerts.py`, `backend/api.py`)

- **Table** `alerts(id, kind, trader, symbol, threshold, created_at, fired_at)`. Kinds:
  - `drawdown`: a trader falls X% below its peak.
  - `trade`: a trader buys or sells a symbol after the alert was created.
  - `price_above` / `price_below`: a symbol crosses a price.
- **Endpoints:** `POST /api/alerts` (validated), `GET /api/alerts`, `DELETE /api/alerts/{id}`.
- **Evaluation:** a single background task started in FastAPI's lifespan builds the snapshot every 2 s, evaluates the alerts, marks fired ones once, and keeps the latest payload. Each stream connection sends the latest payload when it differs from what that connection last sent. This also removes today's one-snapshot-loop-per-connection shortcut. Fired alerts are in the payload; the frontend shows a toast and an alerts list in the sidebar.
- **Tests:** each kind fires exactly once, plus CRUD validation.

### Stretch: limit orders

Resting orders stored in SQLite and checked by the same background task each tick. They fill at the limit price or better, with an idempotent submit. Designed only if M5 is done.

## Decided by Aadi

React for the frontend; A + B + C plus simulator realism; instant fills; build order as above. When M1 lands, reset every account with `uv run -m backend.reset` (all five traders back to $10K with fresh history), so charts and analytics start clean on the new market. Back up `accounts.db` first.

## Calls made by Claude (Aadi can overrule any of these)

- **Value history:** the API never writes agent accounts, because it would race the engine's whole-blob rewrites. Analytics use each account's stored `portfolio_value_time_series` plus its live current value. Your account gets a stored point on every order (via the existing `report()`), inside the order lock. The background task keeps each trader's running peak in memory for drawdown alerts.
- **Price alerts:** `price_above` fires on the first tick the price is at or above the threshold, and `price_below` on the first tick it is at or below. Creating an alert that is already true is rejected with 422, so "crosses" always means a real move.
- **Market hours:** human orders are accepted at any time. You fill at the same price the quote shows, whether live or simulated, and the quote response says which source it used.

## Left to the builder

The exact hash ranges and constants, the ETF list, component file layout, the analytics table's exact columns, toast styling, and whether quote estimates are debounced.
