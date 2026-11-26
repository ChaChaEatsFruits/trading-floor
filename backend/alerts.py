"""Alerts: rules you set on the floor, checked against every snapshot.

Kinds:
- drawdown:     a trader falls `threshold`% below its peak value
- trade:        a trader buys or sells `symbol` after the alert was created
- price_above:  `symbol` trades at or above `threshold`
- price_below:  `symbol` trades at or below `threshold`

`evaluate` is pure: the broadcaster gives it the active alerts, the snapshot, each trader's
peak value and current prices, and records what fires. An alert fires at most once.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Kind = Literal["drawdown", "trade", "price_above", "price_below"]


class AlertIn(BaseModel):
    kind: Kind
    trader: str | None = None
    symbol: str | None = None
    threshold: float | None = Field(default=None, gt=0)

    @field_validator("symbol", mode="before")
    @classmethod
    def normalise_symbol(cls, value):
        return value.strip().upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def required_fields(self):
        needs = {
            "drawdown": ("trader", "threshold"),
            "trade": ("trader", "symbol"),
            "price_above": ("symbol", "threshold"),
            "price_below": ("symbol", "threshold"),
        }[self.kind]
        missing = [f for f in needs if getattr(self, f) in (None, "")]
        if missing:
            raise ValueError(f"{self.kind} alerts need {' and '.join(missing)}")
        if self.kind == "drawdown" and self.threshold >= 100:
            raise ValueError("drawdown threshold is a percentage below 100")
        return self


def evaluate(
    alerts: list[dict], snapshot: dict, peaks: dict[str, float], prices: dict[str, float]
) -> list[tuple[int, str]]:
    """(alert id, message) for every unfired alert whose condition holds now."""
    fired = []
    traders = snapshot["traders"]
    for a in alerts:
        if a["fired_at"]:
            continue
        message = _check(a, traders, peaks, prices)
        if message:
            fired.append((a["id"], message))
    return fired


def _check(a: dict, traders: dict, peaks: dict[str, float], prices: dict[str, float]) -> str | None:
    kind = a["kind"]
    if kind == "drawdown":
        entry, peak = traders.get(a["trader"]), peaks.get(a["trader"])
        if not entry or not peak:
            return None
        down = (peak - entry["detail"]["portfolio_value"]) / peak * 100
        return f"{a['trader']} is down {down:.1f}% from its peak" if down >= a["threshold"] else None
    if kind == "trade":
        entry = traders.get(a["trader"])
        for t in (entry["detail"]["transactions"] if entry else []):
            # Timestamps share the "YYYY-MM-DD HH:MM:SS" local format, so they compare as strings.
            # >= because a trade placed right after creating the alert can land in the same second.
            if t["symbol"] == a["symbol"] and t["timestamp"] >= a["created_at"]:
                side = "bought" if t["quantity"] > 0 else "sold"
                return f"{a['trader']} {side} {abs(t['quantity'])} {a['symbol']} @ ${t['price']:.2f}"
        return None
    price = prices.get(a["symbol"])
    if price is None:
        return None
    if kind == "price_above" and price >= a["threshold"]:
        return f"{a['symbol']} is ${price:.2f}, at or above ${a['threshold']:.2f}"
    if kind == "price_below" and price <= a["threshold"]:
        return f"{a['symbol']} is ${price:.2f}, at or below ${a['threshold']:.2f}"
    return None


def already_true(alert: AlertIn, price: float) -> bool:
    """A price alert that would fire immediately isn't watching for a move, so it's refused."""
    return (alert.kind == "price_above" and price >= alert.threshold) or (
        alert.kind == "price_below" and price <= alert.threshold
    )
