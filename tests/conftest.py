import os
import sqlite3
import tempfile

# Must run before any backend import: backend.database reads this at import time.
os.environ["TRADING_FLOOR_DB"] = os.path.join(tempfile.mkdtemp(prefix="trading-floor-tests-"), "test.db")
os.environ.setdefault("OPENAI_API_KEY", "placeholder-not-a-real-key")

import pytest  # noqa: E402

from backend import database, market  # noqa: E402


@pytest.fixture(autouse=True)
def no_live_market(monkeypatch):
    """Tests never call the Massive API, even when .env has a key: simulator prices only."""
    monkeypatch.setattr(market, "massive_api_key", None)


@pytest.fixture(autouse=True)
def empty_tables():
    """Every test starts from an empty database."""
    yield
    with sqlite3.connect(database.DB) as conn:
        tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'")]
        for table in tables:
            conn.execute(f"DELETE FROM {table}")
