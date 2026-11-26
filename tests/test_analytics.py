import pytest

from backend.accounts import Transaction
from backend.analytics import account_stats


def tx(symbol, quantity, price):
    return Transaction(symbol=symbol, quantity=quantity, price=price, timestamp="2026-11-27 10:00:00", rationale="")


def series(*values):
    return [(f"2026-11-27 10:{i:02d}:00", v) for i, v in enumerate(values)]


def test_max_drawdown_from_peak():
    stats = account_stats(series(10_000, 12_000, 9_000, 11_000), 11_000, [])
    assert stats["max_drawdown_pct"] == pytest.approx(25.0)


def test_drawdown_includes_the_live_value():
    stats = account_stats(series(10_000, 12_000), 6_000, [])
    assert stats["max_drawdown_pct"] == pytest.approx(50.0)


def test_return_uses_live_value():
    assert account_stats(series(10_000), 10_500, [])["return_pct"] == pytest.approx(5.0)


def test_volatility_of_step_returns():
    stats = account_stats(series(100, 110, 99), 99, [], initial=100)
    assert stats["volatility_pct"] == pytest.approx(14.1421, rel=1e-3)  # stdev of +10%, -10%


def test_win_rate_and_best_worst_trade():
    trades = [
        tx("AAPL", 10, 100.0),
        tx("AAPL", -5, 120.0),  # +100 vs avg cost 100
        tx("MSFT", 2, 50.0),
        tx("MSFT", -2, 40.0),  # -20
        tx("AAPL", 10, 130.0),  # avg cost of remaining 15 becomes (5*100 + 10*130)/15 = 120
        tx("AAPL", -15, 126.0),  # +90
    ]
    stats = account_stats(series(10_000), 10_000, trades)
    assert stats["trades"] == 6
    assert stats["win_rate_pct"] == pytest.approx(200 / 3)
    assert stats["best_trade"] == pytest.approx(100.0)
    assert stats["worst_trade"] == pytest.approx(-20.0)


def test_empty_account():
    stats = account_stats([], 10_000, [])
    assert stats == {
        "return_pct": 0.0,
        "max_drawdown_pct": 0.0,
        "volatility_pct": 0.0,
        "trades": 0,
        "win_rate_pct": None,
        "best_trade": None,
        "worst_trade": None,
    }


def test_snapshot_carries_analytics():
    from backend import api

    snap = api.snapshot()
    assert set(snap["analytics"]) == set(snap["traders"])
    assert snap["analytics"]["You"]["trades"] == 0
