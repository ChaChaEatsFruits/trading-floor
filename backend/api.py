"""HTTP API over the trading floor, for a separate frontend to consume.

This serves accounts.db as JSON so the Vite frontend in frontend/ can render it. Everything here is
read-only; the trading floor writes the database out of band.

Run it from the project root so it shares the engine's accounts.db:

    uv run uvicorn backend.api:app --port 8000
"""

import asyncio
import json

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from backend import market
from backend.accounts import Account
from backend.database import read_log
from backend.trading_floor import names, lastnames, short_model_names

# Log colours by step type; the frontend uses them to colour the activity log.
LOG_COLORS = {
    "trace": "#87CEEB",
    "agent": "#00dddd",
    "function": "#00dd00",
    "generation": "#dddd00",
    "response": "#aa00dd",
    "account": "#dd0000",
}
DEFAULT_LOG_COLOR = "#87CEEB"

roster = [
    {"name": name, "lastname": lastname, "model_name": model_name}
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
    """Every trader's detail and recent logs in one payload, for the live stream."""
    return {t["name"]: {"detail": trader_detail(t), "logs": trader_logs(t["name"])} for t in roster}


async def snapshot_events(interval: float = STREAM_INTERVAL_S):
    """Server-Sent Events: send a snapshot only when it differs from the last one sent."""
    # shortcut: each connection builds its own snapshots; share one loop if many viewers ever connect
    last = None
    while True:
        # snapshot() reads SQLite and may fetch live prices, so keep it off the event loop
        payload = json.dumps(await asyncio.to_thread(snapshot))
        if payload != last:
            last = payload
            yield f"data: {payload}\n\n"
        else:
            yield ": keep-alive\n\n"  # an SSE comment, so proxies don't drop an idle connection
        await asyncio.sleep(interval)


@app.get("/api/stream")
def stream() -> StreamingResponse:
    """One live connection that replaces per-trader polling from the dashboard."""
    return StreamingResponse(
        snapshot_events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )
