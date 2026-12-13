
import os
import json
from datetime import datetime
from google import genai

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

MODEL = "gemini-3.5-flash-lite"


def parse_reminder(user_text):
    now = datetime.now().astimezone()

    prompt = f"""
You are a reminder extraction assistant.

Current local date and time: {now.isoformat()}

Extract a reminder from the user's request.

Return ONLY valid JSON in this format:
{{
    "task": "the reminder task",
    "remind_at": "YYYY-MM-DDTHH:MM:SS"
}}

Rules:
- Interpret relative dates using the current date and time.
- Use the local timezone represented by the current date and time.
- If the date or time is missing or ambiguous, return null.
- Do not invent a reminder.
- The reminder must be in the future.

User request: {user_text}
"""

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt
    )

    result = json.loads(response.text)

    if not result.get("task") or not result.get("remind_at"):
        return None

    reminder_time = datetime.fromisoformat(result["remind_at"])

    if reminder_time.tzinfo is not None:
        reminder_time = reminder_time.astimezone().replace(tzinfo=None)

    if reminder_time <= datetime.now():
        return None

    result["remind_at"] = reminder_time.isoformat(timespec="seconds")

    return result


if __name__ == "__main__":
    user_input = input("Test reminder request: ")
    print(parse_reminder(user_input))
