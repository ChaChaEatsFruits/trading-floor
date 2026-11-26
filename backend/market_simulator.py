"""Simulated share prices for when no market data API key is set.

Generates a believable price for a ticker at a moment in time using smooth value
noise. The price is fully determined by the ticker and the timestamp, so the same
inputs always give the same price in every process (the engine and the API agree
without sharing state).

Realism on top of the noise:
- a shared market curve that each stock follows by its own beta, so stocks move together
- per-stock volatility, with broad index ETFs much calmer than single stocks
- earnings gaps: a few hash-chosen days a year where a stock jumps 3-10% and stays there
"""

import hashlib
import math
from datetime import datetime, timezone

EPOCH = datetime(2025, 1, 1, tzinfo=timezone.utc)
OCTAVES = 6  # layers of noise, from a monthly trend down to day-to-day moves
TREND_DAYS = 12  # period of the slowest noise layer; keeps daily moves near real-world size
INTRADAY_AMP = 0.003  # hour-scale wiggle so intraday candles have shape
MAX_BETA = 1.5
GAP_CHANCE = 1 / 63  # about one earnings gap per quarter of trading days
ETFS = {"VTI", "VOO", "SPY", "VXUS", "QQQ", "IWM", "BND", "AGG", "DIA", "EFA", "EEM", "INDA"}


def _seed(ticker: str) -> int:
    """A stable integer derived from the ticker, repeatable across processes."""
    digest = hashlib.sha256(ticker.upper().encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _lattice(seed: int, n: int) -> float:
    """A repeatable pseudo-random value in [-1, 1] at integer point n."""
    digest = hashlib.sha256(f"{seed}:{n}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 0xFFFFFFFF * 2 - 1


def _noise(seed: int, x: float) -> float:
    """Smoothly interpolated noise between the lattice points around x."""
    low = math.floor(x)
    t = x - low
    smooth = t * t * (3 - 2 * t)
    return _lattice(seed, low) * (1 - smooth) + _lattice(seed, low + 1) * smooth


def _wander(seed: int, x: float) -> float:
    """Sum several octaves of noise for a natural trend-plus-wiggle shape."""
    total = 0.0
    normaliser = 0.0
    amplitude = 1.0
    frequency = 1.0
    for _ in range(OCTAVES):
        total += amplitude * _noise(seed, x * frequency)
        normaliser += amplitude
        amplitude /= 2
        frequency *= 2
    return total / normaliser


MARKET_SEED = _seed("__market__")


def _unit(seed: int, salt: str) -> float:
    """A repeatable value in [0, 1) for this seed and purpose."""
    digest = hashlib.sha256(f"{seed}:{salt}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 2**32


def ticker_profile(ticker: str) -> dict:
    """Stable per-ticker traits: market beta, volatility (swing) and daily dollar volume."""
    seed = _seed(ticker)
    etf = ticker.upper() in ETFS
    return {
        "beta": 0.5 + _unit(seed, "beta"),
        "swing": (0.08 + 0.07 * _unit(seed, "swing")) if etf else (0.15 + 0.45 * _unit(seed, "swing")),
        "daily_dollar_volume": (1e9 + 4e9 * _unit(seed, "volume")) if etf else (2e7 + 4.8e8 * _unit(seed, "volume")),
    }


_gap_factors: dict[str, list[float]] = {}


def _gap_factor(ticker: str, day: int) -> float:
    """Product of every earnings gap up to and including `day`, extended and cached incrementally."""
    if ticker.upper() in ETFS or day < 0:
        return 1.0
    seed = _seed(ticker)
    factors = _gap_factors.setdefault(ticker, [])
    while len(factors) <= day:
        k = len(factors)
        previous = factors[-1] if factors else 1.0
        jump = 1.0
        if _unit(seed, f"gap:{k}") < GAP_CHANCE:
            size = 0.03 + 0.07 * _unit(seed, f"size:{k}")
            jump = 1 + size if _unit(seed, f"dir:{k}") < 0.5 else 1 - size
        factors.append(previous * jump)
    return factors[day]


def simulated_price(ticker: str, when: datetime | None = None) -> float:
    """Return a believable, smoothly varying share price for the ticker."""
    when = when or datetime.now(timezone.utc)
    seed = _seed(ticker)
    profile = ticker_profile(ticker)
    base = 20 + seed % 480
    days = (when - EPOCH).total_seconds() / 86400
    # Weighted mix stays within [-1, 1], so with swing <= 0.6 the price stays positive.
    trend = days / TREND_DAYS
    mix = (profile["beta"] * _wander(MARKET_SEED, trend) + _wander(seed, trend)) / (MAX_BETA + 1)
    intraday = INTRADAY_AMP * _noise(seed, days * 24)
    price = base * (1 + profile["swing"] * mix + intraday) * _gap_factor(ticker, math.floor(days))
    return round(max(price, 1.0), 2)
