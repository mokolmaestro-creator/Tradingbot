import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent.parent / "data" / "trades.db"


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket INTEGER,
            symbol TEXT,
            type TEXT,
            volume REAL,
            price_open REAL,
            price_close REAL,
            sl REAL,
            tp REAL,
            profit REAL,
            comment TEXT,
            open_time TEXT,
            close_time TEXT,
            strategy TEXT,
            magic INTEGER
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS daily_stats (
            date TEXT PRIMARY KEY,
            total_pnl REAL,
            trades_count INTEGER,
            winning_trades INTEGER,
            losing_trades INTEGER
        )
    """)
    conn.commit()
    conn.close()


def log_trade(trade_data: dict):
    init_db()
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("""
        INSERT INTO trades (ticket, symbol, type, volume, price_open, price_close,
                            sl, tp, profit, comment, open_time, close_time, strategy, magic)
        VALUES (:ticket, :symbol, :type, :volume, :price_open, :price_close,
                :sl, :tp, :profit, :comment, :open_time, :close_time, :strategy, :magic)
    """, trade_data)
    conn.commit()
    conn.close()


def get_today_pnl() -> float:
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.execute(
        "SELECT COALESCE(SUM(profit), 0) FROM trades WHERE date(close_time) = ?", (today,)
    )
    pnl = cur.fetchone()[0]
    conn.close()
    return pnl


def get_open_positions_count() -> int:
    init_db()
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.execute(
        "SELECT COUNT(*) FROM trades WHERE close_time IS NULL"
    )
    count = cur.fetchone()[0]
    conn.close()
    return count


def format_number(n: float, decimals: int = 5) -> str:
    return f"{n:.{decimals}f}"
