"""Quant: a rules-based algorithmic trader that competes with the LLM agents.

It runs as its own process and talks to the trading floor only through the HTTP API:
it pulls hourly candles with indicators, applies an SMA 20/50 crossover filtered by RSI,
and places market orders with POST /api/orders. Every order gets one Idempotency-Key that
is reused on retries, so a timeout after the server already traded can't double the order.

    uv run -m backend.quant_bot          # API at TRADING_FLOOR_API, default http://127.0.0.1:8000
"""

import math
import os
import time
import uuid
from typing import Callable

import httpx

from backend import candles
from backend.database import write_log

WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "TSLA", "JPM", "V"]
TARGET_POSITION = 0.15  # of portfolio value per position, under the floor's 25% cap
INTERVAL = "1h"
CANDLES = 120
RETRY_DELAYS = [1, 2, 4]  # seconds between attempts
EVERY_SECONDS = int(os.getenv("QUANT_EVERY_SECONDS", "300"))


def request(client: httpx.Client, method: str, path: str, sleep: Callable[[float], None], **kwargs) -> httpx.Response | None:
    """Send with retries on network errors and 5xx; the same kwargs (and so the same key) every time."""
    for attempt, delay in enumerate([0, *RETRY_DELAYS]):
        if delay:
            sleep(delay)
        try:
            response = client.request(method, path, **kwargs)
            if response.status_code < 500:
                return response
        except httpx.TransportError as e:
            print(f"Quant: {method} {path} failed on attempt {attempt + 1} ({e})")
    return None


def run_once(client: httpx.Client, watchlist: list[str], sleep: Callable[[float], None] = time.sleep) -> list[dict]:
    """One pass over the watchlist; returns the orders that filled."""
    account = request(client, "GET", "/api/traders/Quant", sleep)
    if account is None or account.status_code != 200:
        print("Quant: API unavailable, skipping this pass")
        return []
    state = account.json()
    holdings = {h["symbol"]: h["quantity"] for h in state["holdings"]}
    value = state["portfolio_value"]

    placed = []
    for symbol in watchlist:
        response = request(client, "GET", f"/api/candles/{symbol}", sleep, params={"interval": INTERVAL, "limit": CANDLES})
        if response is None or response.status_code != 200:
            continue
        df = candles.with_indicators(response.json())
        decision = candles.signal(df)
        last = df.iloc[-1]
        if decision == "buy" and symbol not in holdings:
            quantity = math.floor(TARGET_POSITION * value / last["close"])
        elif decision == "sell" and symbol in holdings:
            quantity = holdings[symbol]
        else:
            continue
        if quantity < 1:
            continue

        why = f"{decision} {symbol}: close {last['close']:.2f}, SMA20 {last['sma20']:.2f}, SMA50 {last['sma50']:.2f}, RSI {last['rsi14']:.0f}"
        order = {"account": "quant", "symbol": symbol, "side": decision, "quantity": quantity, "rationale": why}
        key = uuid.uuid4().hex  # one key per order, reused by every retry of it
        response = request(client, "POST", "/api/orders", sleep, json=order, headers={"Idempotency-Key": key})
        if response is not None and response.status_code == 201:
            placed.append(response.json())
            write_log("quant", "algo", why)
        else:
            detail = response.json().get("detail") if response is not None else "API unavailable"
            write_log("quant", "algo", f"{why} -> rejected: {detail}")
    return placed


def run_pass(client: httpx.Client, watchlist: list[str]) -> list[dict]:
    """run_once, but an unexpected error (a locked database, an odd response) skips one pass
    instead of killing the bot."""
    try:
        return run_once(client, watchlist)
    except Exception as e:
        print(f"Quant: pass failed ({e}); trying again next time")
        return []


def main() -> None:
    base_url = os.getenv("TRADING_FLOOR_API", "http://127.0.0.1:8000")
    print(f"Quant trading via {base_url} every {EVERY_SECONDS}s on {', '.join(WATCHLIST)}")
    with httpx.Client(base_url=base_url, timeout=30) as client:
        while True:
            for order in run_pass(client, WATCHLIST):
                print(f"Quant: {order['side']} {order['quantity']} {order['symbol']} @ {order['fill_price']:.2f}")
            time.sleep(EVERY_SECONDS)


if __name__ == "__main__":
    main()
