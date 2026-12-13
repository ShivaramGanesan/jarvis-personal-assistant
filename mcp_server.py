
from mcp.server.fastmcp import FastMCP
from datetime import datetime
from reminders import add_reminder, get_reminders, delete_reminder, update_reminder
from groceries import (
    init_grocery_db,
    add_grocery,
    get_groceries,
    update_grocery,
    delete_grocery
)
from screenshots import take_screenshot

from notifications import send_notification

mcp = FastMCP("JARVIS")

@mcp.tool()
def create_reminder(task: str, remind_at: str) -> str:
    """
    Create a reminder for the user.

    Args:
        task: What the user needs to remember.
        remind_at: Reminder date and time in ISO format,
                   for example 2026-12-12T13:30:00.
    """
    reminder_time = datetime.fromisoformat(remind_at)
    now = datetime.now()

    if reminder_time.tzinfo is not None:
        reminder_time = reminder_time.astimezone().replace(tzinfo=None)

    if reminder_time <= now:
        return "Error: The reminder time must be in the future."

    remind_at = reminder_time.isoformat(timespec="seconds")
    try:
        add_reminder(task, remind_at)
        return (
            f"SUCCESS. Reminder created. "
            f"Task: {task}. "
            f"Scheduled for: {reminder_time.strftime('%d %B %Y at %I:%M %p')}."
        )
    except Exception as error:
        return f"Could not create reminder: {error}"


@mcp.tool()
def list_reminders() -> str:
    """List all pending reminders."""
    reminders = get_reminders()

    if not reminders:
        return "There are no pending reminders."

    return "\n".join(
        f"ID: {r[0]}, Task: {r[1]}, Time: {r[2]}"
        for r in reminders
    )

@mcp.tool()
def delete_reminder_tool(reminder_id: int) -> str:
    """
    Delete a pending reminder using its reminder ID.

    Args:
        reminder_id: The ID of the reminder to delete.
    """
    try:
        deleted = delete_reminder(reminder_id)

        if deleted:
            return f"Successfully deleted reminder ID {reminder_id}."

        return (
            f"No pending reminder found with ID {reminder_id}."
        )

    except Exception as error:
        return f"Could not delete reminder: {error}"

@mcp.tool()
def edit_reminder(
    reminder_id: int,
    task: str = None,
    remind_at: str = None
) -> str:
    """
    Edit an existing pending reminder.

    Args:
        reminder_id: ID of the reminder to edit.
        task: New reminder description (optional).
        remind_at: New date and time in ISO format (optional).
    """

    if task is None and remind_at is None:
        return "Error: Provide a new task or reminder time."

    if remind_at:
        try:
            reminder_time = datetime.fromisoformat(remind_at)

            if reminder_time.tzinfo is not None:
                reminder_time = reminder_time.astimezone().replace(
                    tzinfo=None
                )

            if reminder_time <= datetime.now():
                return "Error: Reminder time must be in the future."

            remind_at = reminder_time.isoformat(timespec="seconds")

        except ValueError:
            return "Error: Invalid date/time format."

    try:
        updated = update_reminder(
            reminder_id,
            task,
            remind_at
        )

        if updated:
            return f"Successfully updated reminder ID {reminder_id}."

        return f"No pending reminder found with ID {reminder_id}."

    except Exception as error:
        return f"Could not update reminder: {error}"


@mcp.tool()
def go_to_standby() -> str:
    """
    Put JARVIS into standby mode when the user wants to end
    the current conversation or stop the assistant.
    """
    return "STANDBY_REQUESTED"



@mcp.tool()
def add_grocery_item(item: str, quantity: str = None) -> str:
    """Add an item to the grocery shopping list. Quantity is optional."""
    try:
        add_grocery(item, quantity)
        return f"Added {item}" + (
            f" (quantity: {quantity})" if quantity else ""
        ) + " to the grocery list."
    except Exception as error:
        return f"Could not add grocery item: {error}"


@mcp.tool()
def list_grocery_items() -> str:
    """List all items in the grocery shopping list."""
    items = get_groceries()

    if not items:
        return "The grocery list is empty."

    return "\n".join(
        f"ID: {g[0]}, Item: {g[1]}, Quantity: {g[2] or 'Not specified'}"
        for g in items
    )


@mcp.tool()
def edit_grocery_item(
    grocery_id: int,
    item: str = None,
    quantity: str = None
) -> str:
    """Edit a grocery item's name or quantity using its ID."""
    if item is None and quantity is None:
        return "Error: Provide a new item name or quantity."

    try:
        updated = update_grocery(grocery_id, item, quantity)

        if updated:
            return f"Successfully updated grocery item ID {grocery_id}."

        return f"No grocery item found with ID {grocery_id}."

    except Exception as error:
        return f"Could not update grocery item: {error}"


@mcp.tool()
def delete_grocery_item(grocery_id: int) -> str:
    """Delete a grocery item using its ID."""
    try:
        deleted = delete_grocery(grocery_id)

        if deleted:
            return f"Successfully deleted grocery item ID {grocery_id}."

        return f"No grocery item found with ID {grocery_id}."

    except Exception as error:
        return f"Could not delete grocery item: {error}"

@mcp.tool()
def send_phone_notification(
    message: str,
    title: str = "JARVIS"
) -> str:
    """
    Send a push notification containing a message to the user's phone.
    Use this to send grocery lists, reminders, summaries or other text.
    Args:
        message: The content of the notification.
        title: Optional notification title.
    """
    return send_notification(message, title)

@mcp.tool()
def take_screenshot_tool() -> str:
    """
    Take a screenshot of the user's current computer screen
    and save it in the JARVIS screenshots folder.
    """
    return take_screenshot()

if __name__ == "__main__":
    init_grocery_db()
    mcp.run()
