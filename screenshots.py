
from pathlib import Path
from datetime import datetime
from PIL import ImageGrab


SCREENSHOT_DIR = Path(__file__).parent / "screenshots"


def take_screenshot():
    try:
        SCREENSHOT_DIR.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = SCREENSHOT_DIR / f"screenshot_{timestamp}.png"

        screenshot = ImageGrab.grab()
        screenshot.save(file_path)

        return f"Screenshot saved successfully: {file_path}"

    except Exception as error:
        return f"Could not take screenshot: {error}"
