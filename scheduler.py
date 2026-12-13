
import time
from datetime import datetime
from reminders import get_connection
import pyttsx3

def speak_reminder(message):
    engine = pyttsx3.init()
    engine.setProperty("rate", 175)
    engine.say(message)
    engine.runAndWait()
    engine.stop()


def check_reminders():
    now = datetime.now().isoformat(timespec="seconds")

    with get_connection() as conn:
        due_reminders = conn.execute(
            """
            SELECT id, task
            FROM reminders
            WHERE status = 'pending'
            AND remind_at <= ?
            ORDER BY remind_at
            """,
            (now,)
        ).fetchall()

        for reminder_id, task in due_reminders:
            print(f"\nJARVIS REMINDER: {task}")
            speak_reminder(f"Reminder. {task}")

            conn.execute(
                """
                UPDATE reminders
                SET status = 'completed'
                WHERE id = ?
                """,
                (reminder_id,)
            )


def run_scheduler():
    print("JARVIS: Reminder scheduler started.")

    while True:
        try:
            check_reminders()
        except Exception as error:
            print("Scheduler error:", error)

        time.sleep(5)


if __name__ == "__main__":
    run_scheduler()
