import os

from backend import database


def test_tests_use_a_temp_database():
    assert database.DB == os.environ["TRADING_FLOOR_DB"]
    assert os.path.basename(database.DB) != "accounts.db"
