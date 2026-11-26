"""Performance statistics for one account, for the leaderboard.

Pure functions over data the API already has: the stored portfolio-value history plus the
live value, and the transaction list. Nothing here writes, so it is safe on agent accounts.
"""

import statistics

from .accounts import INITIAL_BALANCE, Transaction


def account_stats(
    series: list[tuple[str, float]],
    current_value: float,
    transactions: list[Transaction],
    initial: float = INITIAL_BALANCE,
) -> dict:
    values = [value for _, value in series]
    if not values or values[-1] != current_value:
        values.append(current_value)  # the live value is the newest point

    peak, max_drawdown = values[0], 0.0
    for value in values:
        peak = max(peak, value)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - value) / peak)

    steps = [b / a - 1 for a, b in zip(values, values[1:]) if a > 0]
    realised = _realised_pnl(transactions)

    return {
        "return_pct": (current_value / initial - 1) * 100 if initial > 0 else 0.0,
        "max_drawdown_pct": max_drawdown * 100,
        "volatility_pct": statistics.stdev(steps) * 100 if len(steps) >= 2 else 0.0,
        "trades": len(transactions),
        "win_rate_pct": 100 * sum(p > 0 for p in realised) / len(realised) if realised else None,
        "best_trade": max(realised) if realised else None,
        "worst_trade": min(realised) if realised else None,
    }


def _realised_pnl(transactions: list[Transaction]) -> list[float]:
    """Profit of each sell against the running average cost of the shares it sold."""
    held: dict[str, tuple[int, float]] = {}  # symbol -> (quantity, average cost)
    pnl = []
    for t in transactions:
        quantity, avg = held.get(t.symbol, (0, 0.0))
        if t.quantity > 0:
            total = quantity + t.quantity
            held[t.symbol] = (total, (quantity * avg + t.quantity * t.price) / total)
        else:
            sold = -t.quantity
            pnl.append((t.price - avg) * sold)
            held[t.symbol] = (quantity - sold, avg if quantity - sold else 0.0)
    return pnl
