# Trading Floor v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn Trading Floor into a full-stack app: a more realistic market, a React frontend, a human account and a rule-based Quant bot trading through an idempotent orders API, analytics, and alerts.

**Architecture:** FastAPI (one uvicorn worker) and the agent engine share `accounts.db`. The API gains write endpoints that touch only the `you` and `quant` accounts, plus one background broadcaster task that builds snapshots, evaluates alerts and feeds every SSE connection. The frontend is rebuilt in React (Vite + TS) with the existing CSS. Quant is a separate process that talks to the API over HTTP.

**Tech Stack:** Python 3.12, FastAPI, SQLite, pandas, httpx, pytest; React 18, TypeScript, Vite 5, uPlot, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-26-trading-floor-v2-design.md`

## Global Constraints

- Simulator prices stay a pure function of `(ticker, time)`; no shared price state.
- The API never writes agent accounts (warren, george, ray, cathie, rakesh); it writes only `you` and `quant`.
- `backend/trading_floor.py` and the agents' prompts and models are not changed.
- Single uvicorn worker. Mark in-process locks with `# shortcut: single worker; use a DB-level guard for multiple workers`.
- Orders: quantity 1–10,000, symbol `^[A-Z.]{1,10}$`, the `Idempotency-Key` header is required, and business failures return 422.
- Same `styles.css` and class names after the React port, so it looks the same as today.
- CI (ruff, pytest, frontend `npm run build`) is green on every push; every milestone ends with a push to `main`.
- Tests never touch the real `accounts.db` (they use the `TRADING_FLOOR_DB` env var pointing at a temp file).

## Review Focus

- **Lowercase or padded symbol in an order** (`" aapl "`): expect it to be normalised to `AAPL`, not a 422. Test in Task 3.
- **Selling more shares than held, or a symbol never held:** expect 422 with a clear message and no state change. Test in Task 3.
- **SSE client connects before the broadcaster's first snapshot:** expect the first event once one exists, with no crash or empty `data:`. Test in Task 6.
- **Candles for a symbol or interval with no data** (`interval=7m`, `limit=0`): expect 422 for a bad interval, and `limit` clamped to 1–500. Test in Task 4.
- **Quant bot when the API is down at startup:** expect it to back off and retry without crashing, and not to trade twice when it comes back. Test in Task 4.

---

### Task 0: Test DB isolation (prerequisite, folded into Task 1's commit)

**Files:** Modify `backend/database.py`; Create `tests/conftest.py`

- [ ] `DB = os.getenv("TRADING_FLOOR_DB", "accounts.db")`. Move table creation into `init_db() -> None` and call it at import. Add `idempotency_keys` and `alerts` tables to `init_db` later in Tasks 3 and 6.
- [ ] `tests/conftest.py`: set `os.environ["TRADING_FLOOR_DB"]` to a temp-dir file and `OPENAI_API_KEY` to a placeholder **before** any `backend` import. Add an autouse fixture that deletes the rows in every table between tests.
- [ ] Run `uv run pytest -q`. Expected: the existing 5 tests pass, and `git status` shows `accounts.db` unchanged.

### Task 1: M1 market realism

**Files:** Modify `backend/market_simulator.py`, `backend/accounts.py`; Test `tests/test_market.py`

**Interfaces (produced):**
- `simulated_price(ticker: str, when: datetime | None = None) -> float` (same signature)
- `ticker_profile(ticker: str) -> dict` with keys `beta: float`, `swing: float`, `daily_dollar_volume: float`
- `fill_price(price: float, quantity: int, side: Literal["buy","sell"], symbol: str) -> float` in `accounts.py`, used by `buy_shares`/`sell_shares` instead of the flat spread

Values: beta in [0.5, 1.5]; swing in [0.15, 0.6]; ETFs `{VTI, VOO, SPY, VXUS, QQQ, IWM, BND, AGG, DIA, EFA, EEM, INDA}` get swing 0.08–0.15 and volume $1B–$5B; other tickers get volume $20M–$500M; about one earnings gap per 63 trading days, ±3–10%; impact k = 0.1; total impact capped at 0.05. Gaps are cached with `functools.lru_cache` per `(ticker, day)`.

- [ ] Write the tests:
  - `test_price_is_deterministic`: same ticker and time give equal prices.
  - `test_etf_calmer_than_stock`: the stdev of daily log returns over 250 days is lower for VTI than for TSLA.
  - `test_stocks_correlate_with_market`: the mean pairwise correlation of daily returns across 8 non-ETF tickers is > 0.2.
  - `test_earnings_gap_exists`: some day in 2026 has |daily return| > 3% for AAPL.
  - `test_bigger_order_worse_fill`: `fill_price(100, 10_000, "buy", "AAPL") > fill_price(100, 10, "buy", "AAPL") > 100`.
  - `test_fill_impact_capped`: a huge order is ≤ 100 × (1 + 0.05 + SPREAD) for a buy.
  - `test_snapshot_speed`: 50 `simulated_price` calls take < 0.1 s.
- [ ] Run `uv run pytest tests/test_market.py -q`. Expected: fails (not defined, or the assertions fail).
- [ ] Implement it. Price = `base * (1 + swing * (beta * w(MARKET) + (1 - beta/1.5) * w(seed)) / norm) * gap_factor(ticker, day)`. Pick the normaliser so the price stays positive. Clamp the final price to ≥ 1.0.
- [ ] Run the full suite plus ruff. Expected: all pass, including the existing position-limit test (update its `24 * 100.2` comment if the fill price changes the arithmetic; keep it buying 24 OK and 26 rejected).
- [ ] Back up the DB (`copy accounts.db accounts.pre-v2.db`), run `uv run -m backend.reset`, then commit `Make the simulated market more realistic` and push. Confirm CI is green.

### Task 2: M2 React port

**Files:** Modify `frontend/package.json`, `frontend/vite.config.ts`, `frontend/index.html`, `frontend/tsconfig.json` (`"jsx": "react-jsx"`). Create `frontend/src/main.tsx`, `App.tsx`, `hooks/useLiveSnapshot.ts`, `components/{Sidebar,TraderPanel,PortfolioChart,Heatmap,ActivityLog,Transactions}.tsx` and `lib/returns.ts`. Delete `main.ts`, `panel.ts`, `chart.ts`, `heatmap.ts`, `log.ts`, `transactions.ts` and `theme.ts` once each is ported. Keep `api.ts`, `state.ts` (the chart-points logic) and `styles.css`.

**Interfaces (produced):**
- `useLiveSnapshot(): Snapshot | null`
- `computeReturns(details: TraderDetail[]): {name: string; pct: number}[]` (sorted descending, the same maths as today's `renderReturns`)
- `<TraderPanel info={TraderInfo} detail={TraderDetail|null} logs={LogRow[]} leader={boolean} />`

- [ ] Add `react`, `react-dom`, `@vitejs/plugin-react`, `@types/react`, `@types/react-dom`, `vitest`, with `"test": "vitest run"`.
- [ ] Write the test `src/lib/returns.test.ts`: two traders with known pnl and value → expected pct, sorted; a zero initial value → 0.
- [ ] Port the components. The index.html body becomes `<div id="root">`. The sidebar markup and theme toggle move into `Sidebar` (theme in `useState`, persisted under the same localStorage key `trading-floor-theme`, still dispatching `themechange`). `PortfolioChart` creates uPlot in `useEffect` on mount, destroys it on unmount, and resizes with a `ResizeObserver`. Heatmap flashes use the previous price kept in a `useRef`.
- [ ] Run `npm test && npm run build`. Expected: pass.
- [ ] Run the API on a free port with the Vite proxy pointed at it, open the dashboard, and compare it with a screenshot of the old one. Expected: same layout, live updates, theme toggle works, no console errors.
- [ ] Add `npm test` to the CI frontend job. Commit `Port the dashboard to React` and push; CI is green.

### Task 3: M3 orders API and the "You" account

**Files:** Create `backend/orders.py`; Modify `backend/api.py`, `backend/database.py`; Create `frontend/src/components/OrderForm.tsx`; Modify `api.ts`, `App.tsx`; Test `tests/test_orders.py`

**Interfaces (produced):**
- Table `idempotency_keys(key TEXT PRIMARY KEY, request_hash TEXT, status_code INT, response_json TEXT, created_at TEXT)`
- `class OrderIn(BaseModel)`: `account: Literal["you","quant"] = "you"`, `symbol: str` (strip and upper-case before the regex check), `side: Literal["buy","sell"]`, `quantity: int` (Field ge=1, le=10_000)
- `place_order(order: OrderIn, key: str) -> tuple[int, dict]` in `orders.py` (status code, body). Holds `ORDER_LOCK` across lookup → execute → store.
- `POST /api/orders` (header `Idempotency-Key`); `GET /api/quote/{symbol}?side=&quantity=` → `{symbol, price, estimated_fill, estimated_total, source: "massive"|"simulator"}`; `POST /api/you/reset`
- Roster entries: `{"name":"You","lastname":"Human","model_name":"You","kind":"human"}` and, from Task 4, `{"name":"Quant","lastname":"Algo","model_name":"SMA/RSI rules","kind":"algo"}`. Agents get `"kind":"agent"`.
- `TraderInfo.kind` is added in `api.ts`; `placeOrder(order, key)` and `getQuote(...)` are added to `api.ts`.

- [ ] Write the tests:
  - `test_buy_succeeds`: 201, body has `fill_price`, and holdings increase.
  - `test_insufficient_funds_422`.
  - `test_sell_unheld_422_no_change` (Review Focus).
  - `test_symbol_normalised` (`" aapl "` → `AAPL`; Review Focus).
  - `test_missing_key_400`.
  - `test_replay_same_key_returns_same_response_one_trade`.
  - `test_same_key_different_body_422`.
  - `test_concurrent_same_key_one_trade`: 2 threads, a barrier, one key → exactly 1 transaction.
  - `test_agent_account_rejected` (`account:"warren"` → 422).
  - `test_quote_matches_fill`.
  - Price is monkeypatched to a fixed 100.0 in all of these.
- [ ] Run them. Expected: fail.
- [ ] Implement it. Request hash = sha256 of the canonical JSON of the validated order. Store 201 and 422 responses, never 5xx. Each order produces one `report()` call (inside the lock), so `you` gets a value-history point. `snapshot()` includes `you` (and `quant` after Task 4).
- [ ] Frontend: `OrderForm` sits at the top of the You panel, which renders first. The quote refreshes with a 300 ms debounce. Submit is disabled while sending. Make one `crypto.randomUUID()` key per attempt and reuse it on a network retry. 422 messages show inline. Add a Vitest test for the form-validation helper `validateOrder(symbol, qty) -> string | null`.
- [ ] Run the full pytest, ruff, `npm test` and build, plus a manual buy in the browser that appears on the leaderboard. Commit `Add orders API with idempotency keys and a human account` and push; CI is green.

### Task 4: M3b candles, indicators and the Quant bot

**Files:** Create `backend/candles.py`, `backend/quant_bot.py`, `frontend/src/components/CandleChart.tsx`; Modify `backend/api.py`, `README.md`; Test `tests/test_candles.py`, `tests/test_quant_bot.py`

**Interfaces (produced):**
- `candles(symbol: str, interval: Literal["5m","1h","1d"], limit: int, end: datetime | None = None) -> list[dict]`. Each dict is `{t: int (unix s), open, high, low, close}`. Built from 12 simulator samples per candle; with a Massive key it tries `RESTClient.get_aggs` first and falls back on any exception.
- `with_indicators(rows: list[dict]) -> pandas.DataFrame` adding columns `sma20`, `sma50`, `rsi14`, `bb_upper`, `bb_lower`
- `signal(df) -> Literal["buy","sell","hold"]`: a cross of sma20 above sma50 on the last candle and rsi14 ≤ 70 → buy; a cross below and rsi14 ≥ 30 → sell; otherwise hold
- `GET /api/candles/{symbol}?interval=1h&limit=200` (limit clamped to 1–500; a bad interval → 422) returns rows plus indicator columns, with NaN sent as null
- `quant_bot.run_once(client: httpx.Client, watchlist: list[str]) -> list[dict]` returns the orders it placed; `main()` loops every `QUANT_EVERY_SECONDS` (default 300). Watchlist `["AAPL","MSFT","NVDA","AMZN","GOOGL","TSLA","JPM","V"]`; target position 15% of portfolio value, under the 25% cap.

- [ ] Write the tests:
  - `test_candle_invariants` (low ≤ open, close ≤ high; consecutive t step equals the interval).
  - `test_sma_rsi_values` on a hand-made rising series (RSI → 100, sma20 > sma50).
  - `test_crossover_signal_fires_on_cross_candle_only`.
  - `test_bad_interval_422` and `test_limit_clamped` (Review Focus).
  - `test_bot_retry_reuses_key_one_trade`: an httpx `MockTransport` raises a timeout on the first POST, then forwards to the TestClient → one transaction, and both POSTs carry the same key.
  - `test_bot_survives_api_down`: every request fails → `run_once` returns `[]` with no exception (Review Focus).
- [ ] Run them. Expected: fail.
- [ ] Implement it. RSI uses Wilder smoothing (`ewm(alpha=1/14, adjust=False)`). Bot retries are 3 attempts with backoff 1/2/4 s (injectable sleep for tests). Each decision writes a log line for `quant` with the price, sma20, sma50 and rsi14.
- [ ] Frontend: `CandleChart` (a uPlot candlestick draw hook with SMA20/50 and Bollinger lines) opens for the symbol in the order form or a clicked heatmap tile. The Quant panel appears with the others.
- [ ] Add the 4th run command to the README. Run all checks and the bot once against a local API. Commit `Add candles, indicators and a rule-based Quant trader` and push; CI is green.

### Task 5: M4 analytics

**Files:** Create `backend/analytics.py`, `frontend/src/components/AnalyticsTable.tsx`; Modify `backend/api.py` (snapshot gets `analytics`), `api.ts`, `App.tsx`; Test `tests/test_analytics.py`

**Interfaces (produced):**
- `account_stats(series: list[tuple[str, float]], current_value: float, transactions: list[Transaction], initial: float = 10_000.0) -> dict` with keys `return_pct`, `max_drawdown_pct`, `volatility_pct`, `trades`, `win_rate_pct` (None if no sells), `best_trade`, `worst_trade` (realised P&L per sell vs the running average cost; None if no sells)
- Snapshot shape becomes `{"traders": {name: {detail, logs}}, "analytics": {name: stats}, "alerts": [...]}`, so update `Snapshot` in `api.ts` and the hook

- [ ] Write the tests: drawdown on `[10k, 12k, 9k, 11k]` = 25%; return with a live value; win rate and best/worst on hand-made buys and sells; an empty series gives zeros and Nones, with no crash.
- [ ] Implement it. Volatility is the stdev of step returns × 100. Wire it into the snapshot.
- [ ] Frontend: a "Leaderboard" toggle in the sidebar swaps the panels for a table sortable by any column.
- [ ] Run all checks. Commit `Add performance analytics` and push; CI is green.

### Task 6: M5 alerts and the shared broadcaster

**Files:** Create `backend/alerts.py`, `frontend/src/components/Alerts.tsx`; Modify `backend/api.py`, `backend/database.py`; Test `tests/test_alerts.py`, update `tests/test_api.py`

**Interfaces (produced):**
- Table `alerts(id INTEGER PRIMARY KEY, kind TEXT, trader TEXT, symbol TEXT, threshold REAL, created_at TEXT, fired_at TEXT)`
- `class AlertIn(BaseModel)`, where `kind` is one of `"drawdown"|"trade"|"price_above"|"price_below"`. Required fields: drawdown → trader and threshold (0–100); trade → trader and symbol; price_* → symbol and threshold > 0.
- `evaluate(alerts: list[dict], snapshot: dict, peaks: dict[str, float], prices: dict[str, float]) -> list[int]`: ids that fire now (pure)
- `Broadcaster` in `api.py`: an async task started in FastAPI `lifespan`. Every 2 s it builds the snapshot, updates peaks, evaluates and marks fired alerts, then sets `latest: str | None` and an `asyncio.Event`. `snapshot_events` waits for `latest` and sends it when it differs from what that connection last sent. Remove the per-connection shortcut comment.
- `POST /api/alerts` (a price alert that is already true → 422), `GET /api/alerts`, `DELETE /api/alerts/{id}` (unknown id → 404). Fired alerts in the snapshot are `[{id, kind, message, fired_at}]` from the last 10 minutes.

- [ ] Write the tests: each kind fires exactly once across two evaluations; a trade alert ignores trades before `created_at`; an already-true price alert → 422; DELETE of an unknown id → 404; the stream waits for the first snapshot and then sends it (Review Focus: no empty `data:`); the change-detection test is updated for the broadcaster.
- [ ] Implement it.
- [ ] Frontend: the sidebar gets an alerts form and list with delete. Newly fired alerts show a toast, using ids seen in a `useRef` so a reconnect doesn't replay them.
- [ ] Run all checks and a manual alert firing in the browser. Commit `Add alerts on a shared snapshot broadcaster` and push; CI is green.

### Task 7: Finish

- [ ] Update README sections (features, run commands, API list) and the resume bullets in `Desktop\CSE\resume\aadinarayan_r_resume_paypal.tex` (one page, with only claims that are built). Recompile with tectonic and check the page count is 1.
- [ ] Do a final whole-branch review, then push.

Stretch (limit orders) is planned only if Task 6 is done.
