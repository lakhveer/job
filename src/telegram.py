"""Telegram notifications for confirmed applications and explicit delivery tests.

Credentials must be configured as TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
"""
from __future__ import annotations

import html
import json
import os
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def _send_message(message: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be configured")

    bot_id, separator, _ = token.partition(":")
    if separator and bot_id.isdigit() and chat_id == bot_id:
        raise RuntimeError(
            "TELEGRAM_CHAT_ID cannot be the bot's own ID. "
            "Use the ID of a Telegram user or group that has started or added the bot."
        )

    body = urlencode({
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    request = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            raw_response = response.read().decode("utf-8", errors="replace")
    except HTTPError as error:
        # Telegram returns a JSON description for errors such as 403 Forbidden.
        # Never include the request URL because it contains the bot token.
        raw_response = error.read().decode("utf-8", errors="replace")
        try:
            details = json.loads(raw_response).get("description", raw_response)
        except (json.JSONDecodeError, AttributeError):
            details = raw_response or error.reason

        if error.code == 403:
            raise RuntimeError(
                "Telegram rejected the message (403 Forbidden): "
                f"{details}. For a private chat, open your bot in Telegram, "
                "press Start or send /start, and verify TELEGRAM_CHAT_ID. "
                "Also check that the bot has not been blocked."
            ) from None
        raise RuntimeError(
            f"Telegram API request failed (HTTP {error.code}): {details}"
        ) from None
    except URLError as error:
        raise RuntimeError(
            f"Could not reach the Telegram API: {error.reason}"
        ) from None

    try:
        result = json.loads(raw_response)
    except json.JSONDecodeError:
        raise RuntimeError("Telegram returned an invalid JSON response") from None

    if not result.get("ok"):
        description = result.get("description", "unknown Telegram API error")
        raise RuntimeError(f"Telegram API rejected the notification: {description}")
    return True


def send_test_notification() -> bool:
    """Send a clearly labelled test message; never represents a real application."""
    return _send_message(
        "<b>TEST: Job agent Telegram notifications are working.</b>\n"
        "This is a delivery test only. No job application was submitted."
    )


def notify_application_result(
    *,
    status: str,
    company: str,
    role: str,
    job_url: str,
    applied_at: str,
) -> bool:
    """Send a message only for a confirmed successful submission."""
    if status.strip().lower() != "submitted":
        return False
    if not job_url.startswith("https://"):
        raise ValueError("job_url must be a verified HTTPS URL")

    message = (
        "<b>Job application submitted successfully</b>\n"
        f"<b>Company:</b> {html.escape(company)}\n"
        f"<b>Role:</b> {html.escape(role)}\n"
        f"<b>Applied at:</b> {html.escape(applied_at)}\n"
        f'<b>Job link:</b> <a href="{html.escape(job_url, quote=True)}">Open job posting</a>'
    )
    return _send_message(message)
