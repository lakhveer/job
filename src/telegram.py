"""Telegram notifications for confirmed applications and explicit delivery tests.

Credentials must be configured as TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
"""
from __future__ import annotations

import html
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _send_message(message: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be configured")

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
    with urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError("Telegram API rejected the notification")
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
