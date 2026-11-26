import asyncio

import pytest
from fastapi.testclient import TestClient

from backend import alerts, api

CREATED = "2026-11-27 10:00:00"


def alert(kind, id=1, trader=None, symbol=None, threshold=None, fired_at=None):
    return {"id": id, "kind": kind, "trader": trader, "symbol": symbol, "threshold": threshold,
            "created_at": CREATED, "fired_at": fired_at}


def snap(value=10_000.0, transactions=()):
    detail = {"portfolio_value": value, "transactions": list(transactions)}
    return {"traders": {"Warren": {"detail": detail, "logs": []}}}


def trade(symbol, quantity, at):
    return {"symbol": symbol, "quantity": quantity, "price": 100.0, "timestamp": at, "rationale": ""}


def ids(fired):
    return [i for i, _ in fired]


def test_drawdown_fires_once():
    a = alert("drawdown", trader="Warren", threshold=5)
    assert ids(alerts.evaluate([a], snap(9_400), {"Warren": 10_000}, {})) == [1]
    assert alerts.evaluate([a], snap(9_600), {"Warren": 10_000}, {}) == []
    a["fired_at"] = "2026-11-27 10:05:00"
    assert alerts.evaluate([a], snap(9_000), {"Warren": 10_000}, {}) == []


def test_trade_alert_ignores_trades_before_it_was_created():
    a = alert("trade", trader="Warren", symbol="TSLA")
    before = snap(transactions=[trade("TSLA", 5, "2026-11-27 09:59:59")])
    assert alerts.evaluate([a], before, {}, {}) == []
    after = snap(transactions=[trade("TSLA", -5, "2026-11-27 10:00:01")])
    fired = alerts.evaluate([a], after, {}, {})
    assert ids(fired) == [1] and "sold" in fired[0][1]


def test_trade_in_the_same_second_as_the_alert_fires():
    # Timestamps have one-second resolution; a trade right after creating the alert can share it.
    a = alert("trade", trader="Warren", symbol="TSLA")
    same_second = snap(transactions=[trade("TSLA", 1, CREATED)])
    assert ids(alerts.evaluate([a], same_second, {}, {})) == [1]


def test_price_alerts():
    above = alert("price_above", id=1, symbol="AAPL", threshold=200)
    below = alert("price_below", id=2, symbol="AAPL", threshold=150)
    assert alerts.evaluate([above, below], snap(), {}, {"AAPL": 175}) == []
    assert ids(alerts.evaluate([above, below], snap(), {}, {"AAPL": 201})) == [1]
    assert ids(alerts.evaluate([above, below], snap(), {}, {"AAPL": 150})) == [2]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api.market, "get_share_price", lambda symbol: 100.0)
    return TestClient(api.app)


def test_create_list_delete(client):
    r = client.post("/api/alerts", json={"kind": "drawdown", "trader": "Warren", "threshold": 5})
    assert r.status_code == 201
    alert_id = r.json()["id"]
    assert [a["id"] for a in client.get("/api/alerts").json()] == [alert_id]
    assert client.delete(f"/api/alerts/{alert_id}").status_code == 204
    assert client.get("/api/alerts").json() == []


def test_delete_unknown_404(client):
    assert client.delete("/api/alerts/999").status_code == 404


def test_already_true_price_alert_422(client):
    r = client.post("/api/alerts", json={"kind": "price_above", "symbol": "AAPL", "threshold": 90})
    assert r.status_code == 422
    assert "already" in r.json()["detail"]


@pytest.mark.parametrize("body", [
    {"kind": "drawdown", "threshold": 5},  # no trader
    {"kind": "drawdown", "trader": "Nobody", "threshold": 5},  # unknown trader
    {"kind": "drawdown", "trader": "Warren", "threshold": 150},  # over 100%
    {"kind": "trade", "trader": "Warren"},  # no symbol
    {"kind": "price_below", "symbol": "AAPL"},  # no threshold
    {"kind": "explode", "symbol": "AAPL"},
])
def test_invalid_alerts_422(client, body):
    assert client.post("/api/alerts", json=body).status_code == 422


class Source:
    def __init__(self):
        self.latest = None


def test_stream_waits_for_the_first_snapshot_then_sends_it():
    source = Source()

    async def first_data():
        events = api.snapshot_events(source, poll=0, keepalive_every=2)
        seen = [await anext(events) for _ in range(3)]  # nothing built yet
        source.latest = '{"traders": {}}'
        seen.append(await anext(events))
        return seen

    seen = asyncio.run(first_data())
    assert all(not e.startswith("data:") for e in seen[:3])
    assert seen[-1] == 'data: {"traders": {}}\n\n'


def test_broadcaster_fires_alert_once_and_publishes_it(client, monkeypatch):
    created = client.post("/api/alerts", json={"kind": "price_below", "symbol": "AAPL", "threshold": 95}).json()
    monkeypatch.setattr(api.market, "get_share_price", lambda symbol: 90.0)
    broadcaster = api.Broadcaster()
    broadcaster.tick()
    broadcaster.tick()
    fired = [a for a in client.get("/api/alerts").json() if a["fired_at"]]
    assert [a["id"] for a in fired] == [created["id"]]
    assert '"alerts": [{"id": %d' % created["id"] in broadcaster.latest
