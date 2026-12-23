# Job Search Agent

A scheduled job-discovery, matching and guarded application agent running on GitHub Actions.

## What it does
- Fetches public job listings from Arbeitnow and Remotive.
- Normalizes, deduplicates and scores listings against `config/preferences.json`.
- Writes dated Markdown and JSON reports under `reports/`.
- Supports automatic applications to **Greenhouse-hosted job forms only** when explicitly enabled and candidate data is configured.
- Records application outcomes in `reports/applications.json` and sends Telegram notifications only after portal confirmation.
- Runs daily at 08:47 Asia/Kolkata and can be started manually from Actions → Daily job search.

## Enable automatic applications

Automatic application is disabled unless the repository variable `AUTO_APPLY_ENABLED` is exactly `true`.

Configure these in GitHub → Settings → Secrets and variables → Actions:

**Repository variable**
- `AUTO_APPLY_ENABLED`: `true` to enable automatic submissions, or `false` to keep discovery-only mode.

**Repository secrets**
- `CANDIDATE_PROFILE_JSON`: JSON containing verified facts, for example:
  `{"first_name":"...","last_name":"...","email":"...","phone":"...","location":"...","linkedin_url":"...","website":"..."}`
- `CANDIDATE_RESUME_BASE64`: base64-encoded PDF resume.
- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`: for confirmed-submission notifications.

Do not put passwords, tokens, identity documents, or private candidate details in repository files. Generate the resume secret from your local PDF with `base64 < resume.pdf`; add the output directly as a GitHub secret, not in chat or source control.

The current `resume/base.md` is a placeholder template, not an application resume. Use your real PDF resume as `CANDIDATE_RESUME_BASE64`. Candidate profile fields must contain accurate information; missing values are not guessed.

## Current application adapter

- Supported: Greenhouse job URLs matching `boards.greenhouse.io/{board}/jobs/{id}` or `job-boards.greenhouse.io/{board}/jobs/{id}`.
- Other job boards are recorded as unsupported; the agent does not blindly submit arbitrary forms.
- The adapter fills standard candidate fields only. It stops if required fields remain unanswered, including custom screening questions.
- CAPTCHA / human-verification challenges stop the application. The agent does not bypass them.
- Maximum five application attempts per workflow run, restricted to jobs scoring at least the configured priority threshold (currently 80/100).
- Previously submitted or pending job URLs are not retried, preventing duplicate submissions.
- A job is marked `submitted` only after the page displays a submission/receipt confirmation. If the submit action has no clear confirmation, its status is `pending` and it is not automatically retried.
- Telegram notification failures do not erase the recorded portal result or trigger a second application.

This is an initial Greenhouse adapter, not universal LinkedIn or all-ATS support. A listing is only auto-applied if its source URL is a supported Greenhouse URL.

## Match scoring (0–100)
- Core role fit: 0–40
- Backend / Java / Node stack: 0–25
- Cloud / distributed systems: 0–15
- Seniority / leadership: 0–10
- Location / work mode: 0–10

A score of 80+ is a keyword-based priority threshold, not guaranteed eligibility or a hiring probability.

## GitHub Actions setup
1. Configure the variable and secrets above.
2. In Settings → Actions → General, enable Read and write permissions so reports can be committed.
3. Run Actions → Daily job search manually.
4. Inspect workflow logs and `reports/applications.json` for `submitted`, `pending`, `blocked`, `unsupported` or `failed` outcomes.

GitHub Actions is a scheduled runner, not an always-on server. Job-source coverage and runner usage are subject to provider and GitHub limits.
