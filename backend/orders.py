"""Orders placed through the HTTP API, by you or the Quant bot, with idempotency keys.

Every order carries an Idempotency-Key. The first request with a key executes and its
response is stored; a retry with the same key and body gets the stored response back
instead of trading again, and the same key with a different body is refused. This is how
payment APIs (PayPal-Request-Id, Stripe's Idempotency-Key) make retries safe.
"""

import hashlib
import json
import re
import threading
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .accounts import Account
from .database import read_idempotency, write_idempotency

SYMBOL = re.compile(r"^[A-Z.]{1,10}$")

# shortcut: single worker; use a DB-level guard for multiple workers.
# Accounts are whole JSON blobs rewritten on every trade, so two concurrent orders for the
# same account would lose one update; the lock serialises key-check -> trade -> store.
ORDER_LOCK = threading.Lock()


class OrderIn(BaseModel):
    account: Literal["you", "quant"] = "you"  # the API can never trade an agent's account
    symbol: str
    side: Literal["buy", "sell"]
    quantity: int = Field(ge=1, le=10_000)
    rationale: str = Field(default="", max_length=500)

    @field_validator("symbol", mode="before")
    @classmethod
    def normalise_symbol(cls, value: str) -> str:
        symbol = str(value).strip().upper()
        if not SYMBOL.match(symbol):
            raise ValueError("symbol must be 1-10 letters or dots, like AAPL or BRK.B")
        return symbol


def place_order(order: OrderIn, key: str) -> tuple[int, dict]:
    """Execute the order once per Idempotency-Key; returns (status code, response body)."""
    request_hash = hashlib.sha256(order.model_dump_json().encode()).hexdigest()
    with ORDER_LOCK:
        stored = read_idempotency(key)
        if stored:
            stored_hash, status, body = stored
            if stored_hash != request_hash:
                return 422, {"detail": "Idempotency-Key was already used for a different request"}
            return status, json.loads(body)

        status, body = _execute(order)
        write_idempotency(key, request_hash, status, json.dumps(body))
        return status, body


def _execute(order: OrderIn) -> tuple[int, dict]:
    account = Account.get(order.account)
    trades_before = len(account.transactions)
    rationale = order.rationale or "Manual order"
    try:
        if order.side == "buy":
            account.buy_shares(order.symbol, order.quantity, rationale)
        else:
            account.sell_shares(order.symbol, order.quantity, rationale)
    except ValueError as e:  # business rules: funds, holdings, position limit
        return 422, {"detail": str(e)}
    except Exception:
        # buy/sell save the trade first and then write logs and a value snapshot. If one of those
        # later writes failed, the trade is real: report it (so the key is stored and a retry
        # replays it) instead of a 500 that a client would retry into a second trade.
        account = Account.get(order.account)
        if len(account.transactions) <= trades_before:
            raise  # nothing was saved; a 500 is honest and a retry is safe
    fill = account.transactions[-1].price
    return 201, {
        "order_id": uuid.uuid4().hex,
        "account": order.account,
        "symbol": order.symbol,
        "side": order.side,
        "quantity": order.quantity,
        "fill_price": fill,
        "notional": fill * order.quantity,
        "balance": account.balance,
    }
