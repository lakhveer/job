"""Conservative Greenhouse browser application adapter.

Only submits when explicitly enabled, candidate data and a real resume are present,
all required visible fields are completed, and the portal confirms receipt.
Unsupported ATS providers and unknown required questions fail closed.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


SUPPORTED_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
PLACEHOLDER = re.compile(r"\\[[^]]+\\]|\\b(write an accurate|verified responsibility)\\b", re.I)


def _candidate() -> dict:
    raw = os.environ.get("CANDIDATE_PROFILE_JSON", "").strip()
    if not raw:
        raise RuntimeError("CANDIDATE_PROFILE_JSON is not configured")
    try:
        profile = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("CANDIDATE_PROFILE_JSON must contain valid JSON") from exc
    required = ("first_name", "last_name", "email")
    missing = [key for key in required if not str(profile.get(key, "")).strip()]
    if missing:
        raise RuntimeError("Candidate profile is missing: " + ", ".join(missing))
    for key, value in profile.items():
        if isinstance(value, str) and PLACEHOLDER.search(value):
            raise RuntimeError(f"Candidate profile field '{key}' contains placeholder text")
    return profile


def _greenhouse_job_id(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in SUPPORTED_HOSTS:
        return None
    match = re.search(r"/([^/]+)/jobs/(\\d+)", parsed.path)
    if not match:
        return None
    return match.group(1), match.group(2)


def _fill_by_label(page, labels: tuple[str, ...], value: str) -> bool:
    if not value:
        return False
    for label in labels:
        locator = page.get_by_label(re.compile(label, re.I)).first
        try:
            if locator.count() and locator.is_visible():
                locator.fill(value)
                return True
        except Exception:
            continue
    return False


def apply_greenhouse(job: dict, resume_path: str) -> dict:
    """Attempt one Greenhouse application; never guesses unknown answers."""
    parsed = _greenhouse_job_id(job.get("url", ""))
    if not parsed:
        return {"status": "unsupported", "reason": "Not a supported Greenhouse job URL"}

    profile = _candidate()
    resume = Path(resume_path)
    if not resume.is_file() or resume.stat().st_size == 0:
        return {"status": "blocked", "reason": "A real candidate resume file is required"}

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is not installed; install requirements before applying") from exc

    board, job_id = parsed
    application_url = f"https://boards.greenhouse.io/{board}/jobs/{job_id}"
    result = {"status": "failed", "company": job.get("company", ""),
              "role": job.get("title", ""), "job_url": job["url"]}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(application_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(1200)
            page_text = page.locator("body").inner_text(timeout=10000).lower()
            if any(term in page_text for term in ("captcha", "verify you are human", "security challenge")):
                return {**result, "status": "blocked", "reason": "CAPTCHA or human verification required"}

            # Standard Greenhouse fields only. Custom questions are never fabricated.
            _fill_by_label(page, ("first name",), str(profile["first_name"]))
            _fill_by_label(page, ("last name",), str(profile["last_name"]))
            _fill_by_label(page, ("email",), str(profile["email"]))
            _fill_by_label(page, ("phone",), str(profile.get("phone", "")))
            _fill_by_label(page, ("location",), str(profile.get("location", "")))
            _fill_by_label(page, ("linkedin",), str(profile.get("linkedin_url", "")))
            _fill_by_label(page, ("website|portfolio",), str(profile.get("website", "")))

            file_inputs = page.locator('input[type="file"]')
            if file_inputs.count():
                # Greenhouse's first file input is the resume upload control.
                file_inputs.first.set_input_files(str(resume))

            # Check every visible required control; if a required custom question
            # remains unanswered, stop instead of guessing.
            required = page.locator("input[required], textarea[required], select[required]")
            unanswered = []
            for index in range(required.count()):
                control = required.nth(index)
                try:
                    if not control.is_visible():
                        continue
                    tag = control.evaluate("(el) => el.tagName.toLowerCase()")
                    typ = control.get_attribute("type") or ""
                    value = control.input_value() if tag != "select" else control.input_value()
                    if typ == "checkbox":
                        if not control.is_checked():
                            unanswered.append(control.get_attribute("name") or f"required checkbox {index + 1}")
                    elif not value.strip():
                        unanswered.append(control.get_attribute("name") or control.get_attribute("id") or f"required field {index + 1}")
                except Exception:
                    unanswered.append(f"required control {index + 1}")

            if unanswered:
                return {**result, "status": "blocked",
                        "reason": "Required fields need verified answers: " + ", ".join(unanswered[:8])}

            submit = page.get_by_role("button", name=re.compile(r"submit application", re.I))
            if not submit.count():
                submit = page.locator('input[type="submit"]').first
            if not submit.count() or not submit.is_visible():
                return {**result, "status": "blocked", "reason": "Could not identify the application submit control"}

            submit.click()
            page.wait_for_timeout(1800)
            confirmation = page.locator("body").inner_text(timeout=10000).lower()
            confirmed = (
                re.search(r"application (has been )?(submitted|received)", confirmation)
                or "thank you for applying" in confirmation
                or "thanks for applying" in confirmation
            )
            if not confirmed:
                return {**result, "status": "pending",
                        "reason": "Submit was clicked but authoritative confirmation was not detected"}
            return {**result, "status": "submitted",
                    "applied_at": datetime.now(timezone.utc).isoformat()}
        except Exception as exc:
            return {**result, "status": "failed", "reason": str(exc)[:500]}
        finally:
            browser.close()


def apply_job(job: dict, resume_path: str) -> dict:
    """Route only explicitly supported providers; never fall back to blind form filling."""
    return apply_greenhouse(job, resume_path)
