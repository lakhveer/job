"""Application-result event boundary.

Call this only after a job portal has returned an authoritative submission
confirmation. This module does not submit applications itself.
"""
from __future__ import annotations

from src.telegram import notify_application_result


def handle_application_result(
    *,
    status: str,
    company: str,
    role: str,
    job_url: str,
    applied_at: str,
) -> bool:
    """Notify Telegram only when the portal-confirmed status is submitted."""
    return notify_application_result(
        status=status,
        company=company,
        role=role,
        job_url=job_url,
        applied_at=applied_at,
    )
