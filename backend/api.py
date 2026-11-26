"""HTTP API over the trading floor, for a separate frontend to consume.

This serves accounts.db as JSON so the React frontend in frontend/ can render it. The agents' accounts
are read-only here (the trading floor engine writes them out of band); the API only ever writes the
"you" and "quant" accounts, through POST /api/orders.

Run it from the project root so it shares the engine's accounts.db:

    uv run uvicorn backend.api:app --port 8000
"""

import asyncio
import os
import json
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timedelta
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from backend import alerts, candles, market
from backend.accounts import Account, Transaction, fill_price
from backend.alerts import AlertIn
from backend.analytics import account_stats
from backend.orders import OrderIn, place_order
from backend.database import create_alert, delete_alert, list_alerts, mark_alert_fired, read_log
from backend.trading_floor import names, lastnames, short_model_names

TIMESTAMP = "%Y-%m-%d %H:%M:%S"  # the same local-time format accounts use for transactions

# Log colours by step type; the frontend uses them to colour the activity log.
LOG_COLORS = {
    "trace": "#87CEEB",
    "agent": "#00dddd",
    "function": "#00dd00",
    "generation": "#dddd00",
    "response": "#aa00dd",
    "account": "#dd0000",
    "algo": "#f5a524",
}
DEFAULT_LOG_COLOR = "#87CEEB"

HUMAN = {"name": "You", "lastname": "Human", "model_name": "You", "kind": "human"}
QUANT = {"name": "Quant", "lastname": "Algo", "model_name": "SMA/RSI rules", "kind": "algo"}
roster = [HUMAN, QUANT] + [
    {"name": name, "lastname": lastname, "model_name": model_name, "kind": "agent"}
    for name, lastname, model_name in zip(names, lastnames, short_model_names)
]
roster_by_name = {trader["name"].lower(): trader for trader in roster}

app = FastAPI(title="Trading Floor")


def average_cost(account: Account, symbol: str) -> float:
    """Average price paid across this symbol's buys, for per-holding profit."""
    spend = sum(t.price * t.quantity for t in account.transactions if t.symbol == symbol and t.quantity > 0)
    bought = sum(t.quantity for t in account.transactions if t.symbol == symbol and t.quantity > 0)
    return spend / bought if bought else 0.0


def holdings_detail(account: Account) -> list[dict]:
    """Current holdings enriched with price, market value and unrealised profit."""
    details = []
    for symbol, quantity in account.holdings.items():
        price = market.get_share_price(symbol)
        cost = average_cost(account, symbol)
        details.append(
            {
                "symbol": symbol,
                "quantity": quantity,
                "price": price,
                "avg_cost": cost,
                "market_value": price * quantity,
                "unrealized_pnl": (price - cost) * quantity,
            }
        )
    return details


def require_trader(name: str) -> dict:
    trader = roster_by_name.get(name.lower())
    if not trader:
        raise HTTPException(status_code=404, detail=f"Unknown trader {name}")
    return trader


@app.get("/api/traders")
def get_traders() -> list[dict]:
    """The traders on the floor."""
    return roster


@app.get("/api/market")
def get_market() -> dict:
    """Which price source is live, and whether the market is open."""
    source = "massive" if market.massive_api_key else "simulator"
    return {"source": source, "is_market_open": market.is_market_open()}


@app.post("/api/orders")
def post_order(order: OrderIn, idempotency_key: str | None = Header(default=None)) -> JSONResponse:
    """Place a market order for you (or the Quant bot); fills instantly at price plus slippage."""
    if not idempotency_key:
        raise HTTPException(status_code=400, detail="Idempotency-Key header is required")
    status, body = place_order(order, idempotency_key)
    return JSONResponse(body, status_code=status)


@app.get("/api/quote/{symbol}")
def get_quote(
    symbol: str,
    side: Literal["buy", "sell"] = "buy",
    quantity: int = Query(default=1, ge=1, le=10_000),
) -> dict:
    """Current price and the estimated fill for this order size, so the form can show the cost."""
    try:
        symbol = OrderIn(symbol=symbol, side=side, quantity=quantity).symbol  # same normalising and validation
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors()[0]["msg"])
    price = market.get_share_price(symbol)
    fill = fill_price(price, quantity, side, symbol)
    return {
        "symbol": symbol,
        "price": price,
        "estimated_fill": fill,
        "estimated_total": fill * quantity,
        "source": "massive" if market.massive_api_key else "simulator",
    }


@app.get("/api/candles/{symbol}")
def get_candles(symbol: str, interval: candles.Interval = "1h", limit: int = 200) -> list[dict]:
    """OHLC candles with SMA 20/50, RSI 14 and Bollinger bands; limit is clamped to 1-500."""
    try:
        symbol = OrderIn(symbol=symbol, side="buy", quantity=1).symbol
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors()[0]["msg"])
    return candles.candles_with_indicators(symbol, interval, max(1, min(limit, 500)))


@app.post("/api/you/reset")
def reset_you() -> dict:
    """Start your account over at $10,000."""
    Account.get("you").reset()
    return {"ok": True}


@app.get("/api/traders/{name}")
def get_trader(name: str) -> dict:
    """A trader's full state: value, profit, holdings, transactions and history."""
    return trader_detail(require_trader(name))


def trader_detail(trader: dict) -> dict:
    name = trader["name"]
    account = Account.get(name)
    holdings = holdings_detail(account)
    portfolio_value = account.balance + sum(h["market_value"] for h in holdings)
    return {
        "name": trader["name"],
        "lastname": trader["lastname"],
        "model_name": trader["model_name"],
        "balance": account.balance,
        "strategy": account.strategy,
        "portfolio_value": portfolio_value,
        "pnl": account.calculate_profit_loss(portfolio_value),
        "holdings": holdings,
        "transactions": account.list_transactions(),
        "time_series": [{"datetime": ts, "value": value} for ts, value in account.portfolio_value_time_series],
    }


@app.get("/api/traders/{name}/logs")
def get_trader_logs(name: str, last_n: int = 13) -> list[dict]:
    """Recent trace and account log lines, oldest first, with their panel colour."""
    require_trader(name)
    return trader_logs(name, last_n)


def trader_logs(name: str, last_n: int = 13) -> list[dict]:
    rows = list(read_log(name, last_n))
    return [
        {"datetime": ts, "type": kind, "message": message, "color": LOG_COLORS.get(kind, DEFAULT_LOG_COLOR)}
        for ts, kind, message in rows
    ]


STREAM_INTERVAL_S = 2.0


def snapshot() -> dict:
    """Every trader's detail, recent logs and performance stats in one payload, for the live stream."""
    traders = {t["name"]: {"detail": trader_detail(t), "logs": trader_logs(t["name"])} for t in roster}
    analytics = {
        name: account_stats(
            [(p["datetime"], p["value"]) for p in entry["detail"]["time_series"]],
            entry["detail"]["portfolio_value"],
            [Transaction(**t) for t in entry["detail"]["transactions"]],
        )
        for name, entry in traders.items()
    }
    return {"traders": traders, "analytics": analytics}


RECENT_ALERTS = timedelta(minutes=10)


class Broadcaster:
    """Builds one snapshot for everyone every few seconds and checks alerts against it.

    Every stream connection reads `latest`, so the database and price work happens once per
    tick no matter how many dashboards are open, and each alert fires exactly once.
    """

    def __init__(self) -> None:
        self.latest: str | None = None
        self.peaks: dict[str, float] = {}  # each trader's highest portfolio value seen

    def tick(self) -> None:
        snap = snapshot()
        for name, entry in snap["traders"].items():
            detail = entry["detail"]
            history = [p["value"] for p in detail["time_series"]]
            self.peaks[name] = max([self.peaks.get(name, 0.0), detail["portfolio_value"], *history])

        active = [a for a in list_alerts() if not a["fired_at"]]
        symbols = {a["symbol"] for a in active if a["kind"] in ("price_above", "price_below")}
        prices = {s: market.get_share_price(s) for s in symbols}
        now = datetime.now()
        for alert_id, message in alerts.evaluate(active, snap, self.peaks, prices):
            mark_alert_fired(alert_id, now.strftime(TIMESTAMP), message)

        cutoff = (now - RECENT_ALERTS).strftime(TIMESTAMP)
        snap["alerts"] = [
            {"id": a["id"], "kind": a["kind"], "message": a["message"], "fired_at": a["fired_at"]}
            for a in list_alerts()
            if a["fired_at"] and a["fired_at"] >= cutoff
        ]
        self.latest = json.dumps(snap)

    async def run(self) -> None:
        while True:
            try:
                # tick() reads SQLite and may fetch live prices, so keep it off the event loop
                await asyncio.to_thread(self.tick)
            except Exception as e:  # one bad tick must not kill the stream for everyone
                print(f"Snapshot failed: {e}")
            await asyncio.sleep(STREAM_INTERVAL_S)


broadcaster = Broadcaster()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(broadcaster.run())
    yield
    task.cancel()


app.router.lifespan_context = lifespan


async def snapshot_events(source, poll: float = 0.5, keepalive_every: int = 30):
    """Server-Sent Events: send the broadcaster's latest snapshot whenever it changes."""
    last = None
    idle = 0
    while True:
        latest = source.latest
        if latest is not None and latest != last:
            last, idle = latest, 0
            yield f"data: {latest}\n\n"
        else:
            idle += 1
            if idle >= keepalive_every:
                idle = 0
                yield ": keep-alive\n\n"  # an SSE comment, so proxies don't drop an idle connection
        await asyncio.sleep(poll)


@app.get("/api/stream")
def stream() -> StreamingResponse:
    """One live connection that replaces per-trader polling from the dashboard."""
    return StreamingResponse(
        snapshot_events(broadcaster), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@app.post("/api/alerts", status_code=201)
def post_alert(alert: AlertIn) -> dict:
    """Create an alert; it fires once, the first time its condition holds."""
    if alert.trader and alert.trader.lower() not in roster_by_name:
        raise HTTPException(status_code=422, detail=f"Unknown trader {alert.trader}")
    trader = roster_by_name[alert.trader.lower()]["name"] if alert.trader else None
    if alert.kind in ("price_above", "price_below"):
        price = market.get_share_price(alert.symbol)
        if alerts.already_true(alert, price):
            raise HTTPException(status_code=422, detail=f"{alert.symbol} is already at ${price:.2f}; pick a level it hasn't reached")
    return create_alert(alert.kind, trader, alert.symbol, alert.threshold, datetime.now().strftime(TIMESTAMP))


@app.get("/api/alerts")
def get_alerts() -> list[dict]:
    return list_alerts()


@app.delete("/api/alerts/{alert_id}", status_code=204)
def remove_alert(alert_id: int) -> Response:
    if not delete_alert(alert_id):
        raise HTTPException(status_code=404, detail=f"No alert {alert_id}")
    return Response(status_code=204)


def mount_frontend(target: FastAPI, dist: Path) -> bool:
    """Serve the built React app at / so the whole floor runs as one service (used by the Docker image).

    Mounted after every /api route is registered, so the API always wins over static files.
    In development the Vite server serves the frontend instead and dist/ may not exist.
    """
    if not (dist / "index.html").is_file():
        return False
    target.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return True


mount_frontend(app, Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parent.parent / "frontend" / "dist")))
