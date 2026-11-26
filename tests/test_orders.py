import threading

import pytest
from fastapi.testclient import TestClient

from backend import accounts, api
from backend.accounts import Account


@pytest.fixture(autouse=True)
def fixed_price(monkeypatch):
    monkeypatch.setattr(accounts, "get_share_price", lambda symbol: 100.0)
    monkeypatch.setattr(api.market, "get_share_price", lambda symbol: 100.0)


@pytest.fixture
def client():
    return TestClient(api.app)


def order(client, key="k1", **body):
    payload = {"symbol": "AAPL", "side": "buy", "quantity": 5} | body
    headers = {"Idempotency-Key": key} if key else {}
    return client.post("/api/orders", json=payload, headers=headers)


def test_buy_succeeds(client):
    r = order(client)
    assert r.status_code == 201
    assert r.json()["fill_price"] > 100.0
    assert Account.get("you").holdings == {"AAPL": 5}


def test_insufficient_funds_422(client):
    r = order(client, symbol="BRK.A", quantity=10_000)
    assert r.status_code == 422
    assert "Insufficient funds" in r.json()["detail"]


def test_sell_unheld_422_no_change(client):
    r = order(client, side="sell")
    assert r.status_code == 422
    you = Account.get("you")
    assert you.holdings == {} and you.balance == accounts.INITIAL_BALANCE


def test_symbol_normalised(client):
    r = order(client, symbol=" aapl ")
    assert r.status_code == 201
    assert r.json()["symbol"] == "AAPL"


def test_missing_key_400(client):
    assert order(client, key=None).status_code == 400


def test_replay_same_key_returns_same_response_one_trade(client):
    first = order(client, key="same")
    second = order(client, key="same")
    assert second.status_code == first.status_code == 201
    assert second.json() == first.json()
    assert len(Account.get("you").transactions) == 1


def test_same_key_different_body_422(client):
    order(client, key="reuse")
    r = order(client, key="reuse", quantity=6)
    assert r.status_code == 422
    assert "different request" in r.json()["detail"]


def test_concurrent_same_key_one_trade(client):
    barrier = threading.Barrier(2)
    codes = []

    def submit():
        barrier.wait()
        codes.append(order(client, key="double-click").status_code)

    threads = [threading.Thread(target=submit) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes == [201, 201]
    assert len(Account.get("you").transactions) == 1


def test_agent_account_rejected(client):
    assert order(client, account="warren").status_code == 422


def test_quote_matches_fill(client):
    quote = client.get("/api/quote/AAPL", params={"side": "buy", "quantity": 5}).json()
    filled = order(client).json()
    assert quote["estimated_fill"] == pytest.approx(filled["fill_price"])
    assert quote["source"] in {"massive", "simulator"}


def test_you_is_on_the_roster(client):
    names = {t["name"]: t["kind"] for t in client.get("/api/traders").json()}
    assert names["You"] == "human" and names["Warren"] == "agent"


def test_reset_you(client):
    order(client)
    assert client.post("/api/you/reset").status_code == 200
    assert Account.get("you").holdings == {}


def test_quote_bad_symbol_422():
    client = TestClient(api.app, raise_server_exceptions=False)
    assert client.get("/api/quote/not a symbol!").status_code == 422


def test_trade_saved_before_a_later_write_fails_is_recorded_once(client, monkeypatch):
    # The trade is saved, then a follow-up write (log/report) fails, e.g. "database is locked".
    import sqlite3

    def locked(*args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(accounts, "write_log", locked)
    first = order(client, key="flaky")
    monkeypatch.undo()
    monkeypatch.setattr(accounts, "get_share_price", lambda symbol: 100.0)
    retry = order(client, key="flaky")
    assert first.status_code == retry.status_code == 201
    assert retry.json() == first.json()
    assert len(Account.get("you").transactions) == 1
