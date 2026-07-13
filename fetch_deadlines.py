"""
Deadline puller for IIMBx (Open edX platform).

Logs in with your own IIMBx credentials, reads your enrolled courses, pulls
each course's assignment/CLA/live-session dates, and writes a single
deadlines.json that the frontend (public/index.html + script.js) reads.

Credentials are NEVER hardcoded here. They're read from environment
variables so you can keep them out of source control:

    IIMBX_EMAIL     - your IIMBx login email
    IIMBX_PASSWORD  - your IIMBx login password

Locally:  set them in a .env file (see .env.example) and this script will
          pick them up via python-dotenv if installed, or export them in
          your shell.
In CI:    store them as GitHub Actions repo secrets (see the workflow file)
          - GitHub Actions injects them as env vars, they're never printed
          to logs.

Usage:
    python fetch_deadlines.py
"""

import json
import os
import sys
from datetime import datetime, timezone

import requests

LMS_BASE = "https://iimbx.edu.in"
OUTPUT_PATH = os.path.join(os.path.dirname(__file__), "public", "deadlines.json")

# Load .env locally if python-dotenv is available (no-op in CI where the
# secrets are already in the environment).
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def login(session: requests.Session, email: str, password: str) -> None:
    """Authenticate against the Open edX login API and leave `session`
    holding a valid edX session cookie for subsequent requests."""

    # Hitting the login page first seeds the CSRF cookie.
    resp = session.get(f"{LMS_BASE}/login", timeout=20)
    resp.raise_for_status()
    csrf_token = session.cookies.get("csrftoken")
    if not csrf_token:
        raise RuntimeError("Could not obtain CSRF token from /login page")

    resp = session.post(
        f"{LMS_BASE}/api/user/v1/account/login_session/",
        json={"email_or_username": email, "password": password},
        headers={
            "X-CSRFToken": csrf_token,
            "Referer": f"{LMS_BASE}/login",
            "Content-Type": "application/json",
        },
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f"Login failed (status {resp.status_code}). "
            f"Response: {resp.text[:500]}"
        )


def get_enrollments(session: requests.Session) -> list[dict]:
    resp = session.get(f"{LMS_BASE}/api/enrollment/v1/enrollment", timeout=20)
    resp.raise_for_status()
    return resp.json()


def get_course_dates(session: requests.Session, course_id: str) -> dict:
    resp = session.get(
        f"{LMS_BASE}/api/course_home/v1/dates/{course_id}", timeout=20
    )
    resp.raise_for_status()
    return resp.json()


def classify(assignment_type: str | None, title: str) -> str:
    text = f"{assignment_type or ''} {title}".lower()
    if "live session" in text or "webinar" in text:
        return "liveSession"
    if "mid-term" in text or "midterm" in text or "mid term" in text:
        return "midterm"
    if "continuous learning assessment" in text or "cla" in text:
        return "cla"
    return "assignment"


def build_deadlines(session: requests.Session) -> dict:
    enrollments = get_enrollments(session)
    courses = []
    deadlines = []

    for enrollment in enrollments:
        if not enrollment.get("is_active"):
            continue
        details = enrollment["course_details"]
        course_id = details["course_id"]
        course_name = details["course_name"]

        courses.append(
            {
                "courseId": course_id,
                "name": course_name,
                "isArchived": False,
            }
        )

        try:
            dates = get_course_dates(session, course_id)
        except requests.HTTPError as exc:
            print(f"  ! skipping {course_id}: {exc}", file=sys.stderr)
            continue

        for block in dates.get("course_date_blocks", []):
            if block.get("date_type") != "assignment-due-date":
                continue
            title = block.get("title") or ""
            assignment_type = block.get("assignment_type")
            deadlines.append(
                {
                    "courseId": course_id,
                    "courseName": course_name,
                    "courseArchived": False,
                    "title": title,
                    "assignmentType": assignment_type,
                    "category": classify(assignment_type, title),
                    "dueAt": block.get("date"),
                    "complete": bool(block.get("complete")),
                    "learnerHasAccess": bool(block.get("learner_has_access")),
                    "link": block.get("link") or "",
                }
            )

    deadlines.sort(key=lambda d: d["dueAt"] or "")

    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "courses": courses,
        "deadlines": deadlines,
    }


def main() -> None:
    email = os.environ.get("IIMBX_EMAIL")
    password = os.environ.get("IIMBX_PASSWORD")
    if not email or not password:
        print(
            "ERROR: set IIMBX_EMAIL and IIMBX_PASSWORD environment variables "
            "(see .env.example).",
            file=sys.stderr,
        )
        sys.exit(1)

    session = requests.Session()
    session.headers.update({"User-Agent": "deadline-tracker/1.0 (personal use)"})

    print("Logging in...")
    login(session, email, password)

    print("Fetching enrollments and course dates...")
    data = build_deadlines(session)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(data['deadlines'])} deadlines across "
          f"{len(data['courses'])} courses to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
