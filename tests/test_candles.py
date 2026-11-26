from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from backend import api, candles

END = datetime(2026, 3, 2, 15, 0, tzinfo=timezone.utc)
STEP = {"5m": 300, "1h": 3600, "1d": 86400}


@pytest.mark.parametrize("interval", ["5m", "1h", "1d"])
def test_candle_invariants(interval):
    rows = candles.candles("AAPL", interval, 30, end=END)
    assert len(rows) == 30
    for row in rows:
        assert row["low"] <= min(row["open"], row["close"]) <= max(row["open"], row["close"]) <= row["high"]
    assert all(b["t"] - a["t"] == STEP[interval] for a, b in zip(rows, rows[1:]))


def rising(n=60):
    return [{"t": i, "open": 100 + i, "high": 101 + i, "low": 99 + i, "close": 100 + i} for i in range(n)]


def test_sma_rsi_values():
    df = candles.with_indicators(rising())
    last = df.iloc[-1]
    assert last["sma20"] == pytest.approx(sum(range(140, 160)) / 20)
    assert last["sma20"] > last["sma50"]
    assert last["rsi14"] == pytest.approx(100)
    assert last["bb_upper"] > last["sma20"] > last["bb_lower"]


def test_crossover_signal_fires_on_cross_candle_only():
    # Falling for 60 candles, then a sharp rally: sma20 crosses above sma50 exactly once.
    closes = [200 - i for i in range(60)] + [140 + 6 * i for i in range(25)]
    rows = [{"t": i, "open": c, "high": c + 1, "low": c - 1, "close": c} for i, c in enumerate(closes)]
    df = candles.with_indicators(rows)
    cross = [i for i in range(51, len(df)) if df["sma20"].iloc[i - 1] <= df["sma50"].iloc[i - 1] < df["sma20"].iloc[i]]
    assert len(cross) == 1
    i = cross[0]
    # RSI is overbought in a rally this steep, so the filter must hold the buy back...
    assert candles.signal(df.iloc[: i + 1], rsi_max=101) == "buy"
    assert candles.signal(df.iloc[: i + 1]) == "hold"
    # ...and the candle before and after the cross is not a signal at all.
    assert candles.signal(df.iloc[:i], rsi_max=101) == "hold"
    assert candles.signal(df.iloc[: i + 2], rsi_max=101) == "hold"


def test_failed_massive_candles_are_not_retried_for_a_while(monkeypatch):
    calls = []

    def failing(*args):
        calls.append(args[0])
        raise RuntimeError("no aggs")

    monkeypatch.setattr(candles.market, "massive_api_key", "set")
    monkeypatch.setattr(candles, "_massive_candles", failing)
    candles.market._massive_failed_at.clear()
    candles.candles("ZZZZ", "1h", 5, end=END)
    candles.candles("ZZZZ", "1h", 5, end=END)
    assert calls == ["ZZZZ"]


def test_bad_interval_422():
    client = TestClient(api.app)
    assert client.get("/api/candles/AAPL", params={"interval": "7m"}).status_code == 422


def test_limit_clamped():
    client = TestClient(api.app)
    assert len(client.get("/api/candles/AAPL", params={"interval": "1h", "limit": 0}).json()) == 1
    assert len(client.get("/api/candles/AAPL", params={"interval": "1h", "limit": 9999}).json()) == 500


def test_candles_endpoint_has_indicators_with_nulls():
    rows = TestClient(api.app).get("/api/candles/AAPL", params={"interval": "1h", "limit": 60}).json()
    assert rows[0]["sma50"] is None  # not enough history yet: JSON null, not NaN
    assert rows[-1]["sma50"] is not None
