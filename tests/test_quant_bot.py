import httpx
import pytest
from fastapi.testclient import TestClient

from backend import api, candles, quant_bot
from backend.accounts import Account


def forwarding_client(fail_first_post=False, always_fail=False):
    """An httpx client whose requests go to the FastAPI app, optionally timing out first."""
    app = TestClient(api.app)
    posts = []

    def handler(request: httpx.Request) -> httpx.Response:
        if always_fail:
            raise httpx.ConnectError("API down", request=request)
        if request.method == "POST":
            posts.append(request.headers.get("Idempotency-Key"))
            if fail_first_post and len(posts) == 1:
                # The server receives and executes the order, but the response is lost.
                app.request("POST", request.url.path, headers=dict(request.headers), content=request.content)
                raise httpx.ReadTimeout("response lost", request=request)
        r = app.request(request.method, str(request.url.raw_path, "ascii"), headers=dict(request.headers), content=request.content)
        return httpx.Response(r.status_code, headers=r.headers, content=r.content)

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api")
    return client, posts


@pytest.fixture
def always_buy(monkeypatch):
    monkeypatch.setattr(candles, "signal", lambda df, **kwargs: "buy")


def test_bot_retry_reuses_key_one_trade(always_buy):
    client, posts = forwarding_client(fail_first_post=True)
    placed = quant_bot.run_once(client, ["AAPL"], sleep=lambda s: None)
    assert len(posts) == 2 and posts[0] == posts[1]
    assert len(placed) == 1
    assert len(Account.get("quant").transactions) == 1


def test_bot_sizes_position_under_the_cap(always_buy):
    client, _ = forwarding_client()
    placed = quant_bot.run_once(client, ["AAPL"], sleep=lambda s: None)
    notional = placed[0]["notional"]
    assert 0.10 * 10_000 < notional <= 0.16 * 10_000


def test_bot_does_not_rebuy_a_held_symbol(always_buy):
    client, _ = forwarding_client()
    quant_bot.run_once(client, ["AAPL"], sleep=lambda s: None)
    assert quant_bot.run_once(client, ["AAPL"], sleep=lambda s: None) == []


def test_bot_survives_api_down():
    client, _ = forwarding_client(always_fail=True)
    assert quant_bot.run_once(client, ["AAPL"], sleep=lambda s: None) == []


def test_quant_is_on_the_roster():
    kinds = {t["name"]: t["kind"] for t in TestClient(api.app).get("/api/traders").json()}
    assert kinds["Quant"] == "algo"


def test_one_bad_pass_does_not_kill_the_bot(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(quant_bot, "run_once", broken)
    assert quant_bot.run_pass(None, ["AAPL"]) == []
