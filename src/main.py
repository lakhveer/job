from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import os

from src.apply import apply_job
from src.application_events import handle_application_result

ROOT = Path(__file__).resolve().parents[1]
PREFS = json.loads((ROOT / "config/preferences.json").read_text(encoding="utf-8"))
REPORTS = ROOT / "reports"
USER_AGENT = "job-search-agent/1.0 (GitHub Actions)"


def fetch_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def plain(value) -> str:
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def normalize_created_at(value) -> str:
    if value is None:
        return ""

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), timezone.utc).isoformat(
                timespec="seconds"
            ).replace("+00:00", "Z")
        except (OverflowError, OSError, ValueError):
            return ""

    text = str(value).strip()
    if not text:
        return ""

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def get_listings() -> list[dict]:
    found = []
    # Arbeitnow public API
    try:
        data = fetch_json("https://www.arbeitnow.com/api/job-board-api")
        for item in data.get("data", []):
            found.append({
                "source": "Arbeitnow", "title": plain(item.get("title")),
                "company": plain(item.get("company_name")),
                "location": plain(item.get("location")),
                "description": plain(item.get("description")),
                "url": item.get("url", ""), "created_at": normalize_created_at(item.get("created_at")),
                "remote": bool(item.get("remote")), "job_type": plain(item.get("job_type")),
            })
    except Exception as exc:
        print(f"WARN Arbeitnow fetch failed: {exc}", file=sys.stderr)

    # Remotive public API
    try:
        data = fetch_json("https://remotive.com/api/remote-jobs?limit=100")
        for item in data.get("jobs", []):
            found.append({
                "source": "Remotive", "title": plain(item.get("title")),
                "company": plain(item.get("company_name")),
                "location": plain(item.get("candidate_required_location")),
                "description": plain(item.get("description")),
                "url": item.get("url", ""), "created_at": normalize_created_at(item.get("publication_date")),
                "remote": True, "job_type": plain(item.get("job_type")),
            })
    except Exception as exc:
        print(f"WARN Remotive fetch failed: {exc}", file=sys.stderr)

    # Only listings with a real source URL are eligible for scoring.
    unique = {}
    for job in found:
        url = job.get("url", "").strip()
        if url.startswith("https://"):
            unique[url] = job
    return list(unique.values())


def tokens_in(text: str, terms: list[str]) -> list[str]:
    haystack = plain(text).lower()
    return [term for term in terms if term.lower() in haystack]


def score_job(job: dict) -> dict:
    title = job["title"].lower()
    description = job["description"].lower()
    location = job["location"].lower()
    combined = f"{title} {description}"

    role_hits = tokens_in(title, PREFS["role_terms"])
    backend_hits = tokens_in(combined, PREFS["backend_terms"])
    distributed_hits = tokens_in(combined, PREFS["distributed_terms"])
    leadership_hits = tokens_in(combined, PREFS["leadership_terms"])

    # Bounded, explainable points; multiple synonyms do not inflate beyond category cap.
    role = min(40, 12 * bool(role_hits) + 7 * min(max(len(role_hits) - 1, 0), 4))
    backend = min(25, 8 * bool(backend_hits) + 3 * min(max(len(backend_hits) - 1, 0), 6))
    distributed = min(15, 5 * bool(distributed_hits) + 2 * min(max(len(distributed_hits) - 1, 0), 5))
    leadership = min(10, 5 * bool(leadership_hits) + 2 * min(max(len(leadership_hits) - 1, 0), 3))

    remote_match = job["remote"] or any(x in location for x in ["remote", "india", "anywhere"])
    location_match = any(x.lower() in location for x in PREFS["locations"])
    location_score = 10 if remote_match and (location_match or job["remote"]) else (6 if location_match else 0)

    total = min(100, role + backend + distributed + leadership + location_score)
    job.update({
        "score": total,
        "score_breakdown": {
            "core_role_40": role, "backend_stack_25": backend,
            "cloud_distributed_15": distributed, "leadership_10": leadership,
            "location_work_mode_10": location_score,
        },
        "matched_terms": {
            "role": role_hits, "backend": backend_hits,
            "distributed": distributed_hits, "leadership": leadership_hits,
        },
        "priority": total >= PREFS["minimum_score_for_priority"],
    })
    return job


def sort_jobs(jobs: list[dict]) -> list[dict]:
    return sorted(
        jobs,
        key=lambda job: (
            int(job["score"]),
            normalize_created_at(job.get("created_at")),
        ),
        reverse=True,
    )


def run_auto_apply(jobs: list[dict]) -> list[dict]:
    """Apply only supported, high-priority jobs and persist idempotency state."""
    if os.environ.get("AUTO_APPLY_ENABLED", "").strip().lower() != "true":
        print("Auto-apply disabled; discovery only.")
        return []

    resume_path = os.environ.get("CANDIDATE_RESUME_PATH", "/tmp/candidate-resume.pdf")
    if not os.environ.get("CANDIDATE_PROFILE_JSON", "").strip() or not Path(resume_path).is_file():
        print("Auto-apply enabled but verified candidate profile or PDF resume is missing; skipping submissions.")
        return []
    history_path = REPORTS / "applications.json"
    try:
        history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    except (json.JSONDecodeError, OSError):
        raise RuntimeError("reports/applications.json is unreadable; refusing to risk duplicate applications")

    seen = {
        item.get("job_url") for item in history
        if item.get("status") in {"submitted", "pending"}
    }
    results = []
    eligible = [job for job in jobs if job.get("priority") and job.get("url") not in seen]
    for job in eligible[:5]:
        result = apply_job(job, resume_path)
        results.append(result)
        history.append(result)
        # Persist portal result before notification so Telegram failures cannot
        # cause a second application attempt on the next scheduled run.
        history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
        if result.get("status") == "submitted":
            try:
                handle_application_result(
                    status="submitted",
                    company=result.get("company", ""),
                    role=result.get("role", ""),
                    job_url=result["job_url"],
                    applied_at=result.get("applied_at", ""),
                )
            except Exception as exc:
                print(f"WARN application confirmed but Telegram notification failed: {exc}", file=sys.stderr)
        print(f"Application result: {result.get('status')} — {job.get('company')} / {job.get('title')}: {result.get('reason', '')}")

    return results


def main() -> None:
    REPORTS.mkdir(exist_ok=True)
    jobs = [score_job(j) for j in get_listings()]
    jobs = sort_jobs(jobs)
    application_results = run_auto_apply(jobs)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    json_path = REPORTS / f"{today}.json"
    md_path = REPORTS / f"{today}.md"
    json_path.write_text(json.dumps(jobs, indent=2, ensure_ascii=False), encoding="utf-8")

    confirmed_count = sum(result.get("status") == "submitted" for result in application_results)
    lines = [
        f"# Job Search Report — {today} (UTC)", "",
        f"- Candidate profile: {PREFS['candidate_name']}",
        f"- Listings evaluated: {len(jobs)}",
        f"- Review-priority threshold: {PREFS['minimum_score_for_priority']}/100",
        f"- Auto-apply attempts this run: {len(application_results)}",
        f"- Confirmed submissions this run: {confirmed_count}", "",
    ]
    if not jobs:
        lines += ["No listings were retrieved. Check the workflow logs and source availability.", ""]
    for i, job in enumerate(jobs[:50], 1):
        b = job["score_breakdown"]
        lines += [
            f"## {i}. {job['title']} — {job['company']} ({job['score']}/100)",
            f"- Source: {job['source']} | Location: {job['location'] or 'Not specified'}",
            f"- Type: {job['job_type'] or 'Not specified'} | Published: {job['created_at'] or 'Not specified'}",
            f"- Score: role {b['core_role_40']}/40, backend {b['backend_stack_25']}/25, distributed {b['cloud_distributed_15']}/15, leadership {b['leadership_10']}/10, location {b['location_work_mode_10']}/10",
            f"- Matched terms: {', '.join(sum(job['matched_terms'].values(), [])) or 'No configured terms'}",
            f"- Apply / verify: {job['url']}", "",
        ]
    lines += ["## Safety", "The score is a keyword-based prioritization aid, not a hiring probability. Only supported Greenhouse forms are attempted; unknown required fields and human-verification challenges are skipped. A submission is reported only after portal confirmation.", ""]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Evaluated {len(jobs)} jobs; report: {md_path}")


if __name__ == "__main__":
    main()
