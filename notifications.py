
import requests

NTFY_TOPIC = "jarvis-shivaram-8x7k2p9m"
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"


def send_notification(message: str, title: str = "JARVIS") -> str:
    try:
        response = requests.post(
            NTFY_URL,
            data=message.encode("utf-8"),
            headers={
                "Title": title,
                "Priority": "default"
            },
            timeout=15
        )

        response.raise_for_status()

        return "Notification sent successfully to your phone."

    except Exception as error:
        return f"Could not send notification: {error}"
