
import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).parent / "jarvis.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task TEXT NOT NULL,
                remind_at TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
        """)


def add_reminder(task, remind_at):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO reminders (task, remind_at, created_at)
            VALUES (?, ?, ?)
            """,
            (
                task,
                remind_at,
                datetime.now().isoformat(timespec="seconds")
            )
        )



def delete_reminder(reminder_id):
    with get_connection() as conn:
        cursor = conn.execute(
            """
            DELETE FROM reminders
            WHERE id = ? AND status = 'pending'
            """,
            (reminder_id,)
        )
        return cursor.rowcount > 0



def get_reminders():
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT id, task, remind_at
            FROM reminders
            WHERE status = 'pending'
            ORDER BY remind_at
            """
        ).fetchall()

def update_reminder(reminder_id, task=None, remind_at=None):

    if task is None and remind_at is None:
        return False

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE reminders
            SET task = COALESCE(?, task),
                remind_at = COALESCE(?, remind_at)
            WHERE id = ? AND status = 'pending'
            """,
            (task, remind_at, reminder_id)
        )

        return cursor.rowcount > 0


if __name__ == "__main__":
    init_db()

    add_reminder(
        "Test reminder",
        "2026-12-13T10:00:00"
    )

    print("\nSaved reminders:")
    for reminder in get_reminders():
        print(reminder)
