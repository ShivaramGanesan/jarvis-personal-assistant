
import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).parent / "jarvis.db"


def init_grocery_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS groceries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item TEXT NOT NULL,
                quantity TEXT,
                created_at TEXT NOT NULL
            )
        """)


def add_grocery(item, quantity=None):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO groceries (item, quantity, created_at)
            VALUES (?, ?, ?)
            """,
            (
                item,
                quantity,
                datetime.now().isoformat(timespec="seconds")
            )
        )


def get_groceries():
    with sqlite3.connect(DB_PATH) as conn:
        return conn.execute(
            """
            SELECT id, item, quantity
            FROM groceries
            ORDER BY created_at
            """
        ).fetchall()


def update_grocery(grocery_id, item=None, quantity=None):
    if item is None and quantity is None:
        return False

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            """
            UPDATE groceries
            SET item = COALESCE(?, item),
                quantity = COALESCE(?, quantity)
            WHERE id = ?
            """,
            (item, quantity, grocery_id)
        )

        return cursor.rowcount > 0


def delete_grocery(grocery_id):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            "DELETE FROM groceries WHERE id = ?",
            (grocery_id,)
        )

        return cursor.rowcount > 0
