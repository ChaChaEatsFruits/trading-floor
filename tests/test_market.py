import math
import statistics
import time
from datetime import datetime, timedelta, timezone

from backend import market_simulator as sim
from backend.accounts import SPREAD, fill_price

START = datetime(2026, 1, 2, 16, tzinfo=timezone.utc)


def daily_returns(ticker, days=250):
    prices = [sim.simulated_price(ticker, START + timedelta(days=d)) for d in range(days + 1)]
    return [math.log(b / a) for a, b in zip(prices, prices[1:])]


def test_price_is_deterministic():
    assert sim.simulated_price("AAPL", START) == sim.simulated_price("AAPL", START)


def test_etf_calmer_than_stock():
    assert statistics.stdev(daily_returns("VTI")) < 0.5 * statistics.stdev(daily_returns("TSLA"))


def test_daily_moves_are_real_world_sized():
    for ticker in ["AAPL", "MSFT", "TSLA", "JPM"]:
        assert 0.005 < statistics.stdev(daily_returns(ticker)) < 0.04
    for etf in ["VTI", "SPY"]:
        assert statistics.stdev(daily_returns(etf)) < 0.01


def test_stocks_correlate_with_market():
    tickers = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "TSLA", "JPM", "V"]
    series = [daily_returns(t) for t in tickers]
    pairs = [statistics.correlation(a, b) for i, a in enumerate(series) for b in series[i + 1:]]
    assert statistics.mean(pairs) > 0.2


def test_earnings_gap_exists():
    first = (START - sim.EPOCH).days
    factors = [sim._gap_factor("AAPL", d) for d in range(first, first + 366)]
    assert max(abs(b / a - 1) for a, b in zip(factors, factors[1:])) >= 0.03
    assert all(sim._gap_factor("VTI", d) == 1.0 for d in range(first, first + 366))


def test_bigger_order_worse_fill():
    assert fill_price(100.0, 10_000, "buy", "AAPL") > fill_price(100.0, 10, "buy", "AAPL") > 100.0
    assert fill_price(100.0, 10_000, "sell", "AAPL") < fill_price(100.0, 10, "sell", "AAPL") < 100.0


def test_fill_impact_capped():
    assert fill_price(100.0, 10_000_000, "buy", "AAPL") <= 100.0 * (1 + 0.05 + SPREAD) + 1e-9


def test_snapshot_speed():
    sim.simulated_price("WARMUP", START)
    began = time.perf_counter()
    for i in range(50):
        sim.simulated_price(f"T{i % 10}", START + timedelta(minutes=i))
    assert time.perf_counter() - began < 0.1


def test_failed_massive_lookup_is_not_retried_for_a_while(monkeypatch):
    from backend import market

    calls = []

    def failing(symbol):
        calls.append(symbol)
        raise RuntimeError("no price")

    monkeypatch.setattr(market, "massive_api_key", "set")
    monkeypatch.setattr(market, "get_share_price_massive", failing)
    market._massive_failed_at.clear()
    first = market.get_share_price("ZZZZ")
    second = market.get_share_price("ZZZZ")
    assert calls == ["ZZZZ"]  # second call goes straight to the simulator
    assert first > 0 and second > 0
