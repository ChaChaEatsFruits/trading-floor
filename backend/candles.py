"""OHLC candlesticks and technical indicators.

Candles come from Massive's aggregates when a key is set and it answers, otherwise they are
built from the simulator by sampling the (pure) price function across each interval. The
indicators are the classic trio a rules-based trader uses: moving averages, RSI and
Bollinger bands, computed with pandas.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Literal

import pandas as pd

from . import market
from .market_simulator import simulated_price

Interval = Literal["5m", "1h", "1d"]
STEP_SECONDS = {"5m": 300, "1h": 3600, "1d": 86400}
MASSIVE_SPAN = {"5m": (5, "minute"), "1h": (1, "hour"), "1d": (1, "day")}
SAMPLES_PER_CANDLE = 12


def candles(symbol: str, interval: Interval, limit: int, end: datetime | None = None) -> list[dict]:
    """The last `limit` closed-or-current candles up to `end`, oldest first: {t, open, high, low, close}."""
    end = end or datetime.now(timezone.utc)
    cache_key = f"candles:{symbol}"  # shares market.py's failure cache, so a down API is skipped for a while
    failed_at = market._massive_failed_at.get(cache_key)
    if market.massive_api_key and (failed_at is None or time.monotonic() - failed_at > market.MASSIVE_RETRY_AFTER_S):
        try:
            rows = _massive_candles(symbol, interval, limit, end)
            if len(rows) == limit:
                market._massive_failed_at.pop(cache_key, None)
                return rows
        except Exception as e:
            print(f"Massive candles unavailable for {symbol} ({e}); using simulated candles")
        market._massive_failed_at[cache_key] = time.monotonic()
    return _simulated_candles(symbol, interval, limit, end)


def _simulated_candles(symbol: str, interval: Interval, limit: int, end: datetime) -> list[dict]:
    step = STEP_SECONDS[interval]
    last_start = int(end.timestamp()) // step * step
    rows = []
    for start in range(last_start - (limit - 1) * step, last_start + 1, step):
        # Samples run from the open to the next candle's open, so consecutive candles join up.
        prices = [
            simulated_price(symbol, datetime.fromtimestamp(start + step * k / SAMPLES_PER_CANDLE, timezone.utc))
            for k in range(SAMPLES_PER_CANDLE + 1)
        ]
        rows.append({"t": start, "open": prices[0], "high": max(prices), "low": min(prices), "close": prices[-1]})
    return rows


def _massive_candles(symbol: str, interval: Interval, limit: int, end: datetime) -> list[dict]:
    multiplier, timespan = MASSIVE_SPAN[interval]
    start = end - timedelta(seconds=STEP_SECONDS[interval] * limit * 3)  # pad for nights and weekends
    aggs = market.RESTClient(market.massive_api_key).get_aggs(
        symbol, multiplier, timespan, start, end, limit=limit * 3
    )
    rows = [
        {"t": int(a.timestamp // 1000), "open": a.open, "high": a.high, "low": a.low, "close": a.close}
        for a in aggs
    ]
    return rows[-limit:]


def with_indicators(rows: list[dict]) -> pd.DataFrame:
    """Candles plus sma20, sma50, rsi14 (Wilder) and Bollinger bands (20, 2 sigma)."""
    df = pd.DataFrame(rows)
    close = df["close"].astype(float)
    df["sma20"] = close.rolling(20).mean()
    df["sma50"] = close.rolling(50).mean()
    delta = close.diff()
    avg_gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rsi = 100 - 100 / (1 + avg_gain / avg_loss)
    df["rsi14"] = rsi.where(avg_loss != 0, 100.0).where(avg_gain.notna())
    std = close.rolling(20).std(ddof=0)
    df["bb_upper"] = df["sma20"] + 2 * std
    df["bb_lower"] = df["sma20"] - 2 * std
    return df


def signal(df: pd.DataFrame, rsi_max: float = 70, rsi_min: float = 30) -> Literal["buy", "sell", "hold"]:
    """SMA 20/50 crossover on the last candle, filtered by RSI so we don't buy overbought or sell oversold."""
    if len(df) < 2:
        return "hold"
    prev, last = df.iloc[-2], df.iloc[-1]
    if pd.isna([prev["sma20"], prev["sma50"], last["sma20"], last["sma50"], last["rsi14"]]).any():
        return "hold"
    if prev["sma20"] <= prev["sma50"] and last["sma20"] > last["sma50"]:
        return "buy" if last["rsi14"] <= rsi_max else "hold"
    if prev["sma20"] >= prev["sma50"] and last["sma20"] < last["sma50"]:
        return "sell" if last["rsi14"] >= rsi_min else "hold"
    return "hold"


def candles_with_indicators(symbol: str, interval: Interval, limit: int) -> list[dict]:
    """JSON-ready rows: indicator values are null until there is enough history for them."""
    df = with_indicators(candles(symbol, interval, limit))
    return df.astype(object).where(df.notna(), None).to_dict("records")
