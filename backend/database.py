import os
import sqlite3
import json
from dotenv import load_dotenv

load_dotenv(override=True)

# Tests point this at a temp file so they never touch the real accounts.db.
DB = os.getenv("TRADING_FLOOR_DB", "accounts.db")


def init_db() -> None:
    with sqlite3.connect(DB) as conn:
        cursor = conn.cursor()
        cursor.execute('CREATE TABLE IF NOT EXISTS accounts (name TEXT PRIMARY KEY, account TEXT)')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                datetime DATETIME,
                type TEXT,
                message TEXT
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS idempotency_keys (
                key TEXT PRIMARY KEY,
                request_hash TEXT,
                status_code INTEGER,
                response_json TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        ''')
        conn.commit()


init_db()

def write_account(name, account_dict):
    json_data = json.dumps(account_dict)
    with sqlite3.connect(DB) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO accounts (name, account)
            VALUES (?, ?)
            ON CONFLICT(name) DO UPDATE SET account=excluded.account
        ''', (name.lower(), json_data))
        conn.commit()

def read_account(name):
    with sqlite3.connect(DB) as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT account FROM accounts WHERE name = ?', (name.lower(),))
        row = cursor.fetchone()
        return json.loads(row[0]) if row else None
    
def write_log(name: str, type: str, message: str):
    """
    Write a log entry to the logs table.
    
    Args:
        name (str): The name associated with the log
        type (str): The type of log entry
        message (str): The log message
    """
    
    with sqlite3.connect(DB) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO logs (name, datetime, type, message)
            VALUES (?, datetime('now'), ?, ?)
        ''', (name.lower(), type, message))
        conn.commit()

def read_log(name: str, last_n=10):
    """
    Read the most recent log entries for a given name.
    
    Args:
        name (str): The name to retrieve logs for
        last_n (int): Number of most recent entries to retrieve
        
    Returns:
        list: A list of tuples containing (datetime, type, message)
    """
    with sqlite3.connect(DB) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT datetime, type, message FROM logs 
            WHERE name = ? 
            ORDER BY datetime DESC
            LIMIT ?
        ''', (name.lower(), last_n))
        
        return reversed(cursor.fetchall())

def read_idempotency(key: str) -> tuple[str, int, str] | None:
    """(request_hash, status_code, response_json) stored for an Idempotency-Key, if any."""
    with sqlite3.connect(DB) as conn:
        return conn.execute(
            "SELECT request_hash, status_code, response_json FROM idempotency_keys WHERE key = ?", (key,)
        ).fetchone()


def write_idempotency(key: str, request_hash: str, status_code: int, response_json: str) -> None:
    with sqlite3.connect(DB) as conn:
        conn.execute(
            "INSERT INTO idempotency_keys (key, request_hash, status_code, response_json) VALUES (?, ?, ?, ?)",
            (key, request_hash, status_code, response_json),
        )
