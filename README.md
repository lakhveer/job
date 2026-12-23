# Job Search Agent

A scheduled job-discovery and matching agent that runs on GitHub Actions (no always-on server required).

## What it does
- Fetches public job listings from Arbeitnow and Remotive.
- Normalizes listings, removes duplicates, and scores them against `config/preferences.json`.
- Writes a dated Markdown report and machine-readable JSON under `reports/`.
- Runs daily at 08:47 IST and can also be started manually from **Actions → Daily job search**.

## Setup
1. Edit `config/preferences.json` with target roles, locations, work modes and scoring terms.
2. Replace the template in `resume/base.md` with your accurate resume. Do not add credentials or sensitive identity data.
3. In GitHub, open **Settings → Actions → General → Workflow permissions**, enable **Read and write permissions**, and save.
4. Open **Actions → Daily job search → Run workflow** for the first run. Scheduled runs then execute daily.

GitHub Actions is a scheduled runner, not a persistent server. Usage is subject to GitHub Actions plan limits.

## Match scoring (0–100)
- Core role fit: 0–40
- Backend / Java / Node stack: 0–25
- Cloud / distributed systems: 0–15
- Seniority / leadership: 0–10
- Location / work mode: 0–10

The report explains each component. A score of 80+ means **review priority**, not guaranteed eligibility.

## Telegram notification configuration
- Configure `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` as repository Actions secrets.
- `src/application_events.py` is the integration boundary: a portal adapter must call `handle_application_result(status="submitted", ...)` only after it receives authoritative submission confirmation.
- The notifier rejects non-HTTPS job URLs and does not send for statuses other than `submitted`.
- Unit tests in `tests/test_telegram.py` mock Telegram's HTTP API; they validate message construction and fail-closed behavior without sending a real Telegram message.

The current product still has no job-portal submission adapter. Therefore, it cannot apply to jobs or produce real application-success events yet. The notifier is connected to the application-result event boundary, not to an automated apply engine.

## Important safeguards
This version is discovery-only. It does **not** submit applications, log into job portals, solve CAPTCHAs, or automatically send application-success notifications. Auto-submission requires an approved portal/browser integration, verified candidate facts, and explicit per-application authorization. Never put passwords, OAuth tokens, or API keys in repository files.

Resume tailoring is intentionally not automated until a complete factual resume is supplied. The agent must not invent employers, dates, qualifications, skills, or achievements.

## Sources
- Arbeitnow public job API
- Remotive public remote-jobs API

Source availability and listing coverage vary; always verify the original job page before applying.
