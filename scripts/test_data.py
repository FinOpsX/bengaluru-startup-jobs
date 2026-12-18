#!/usr/bin/env python3
"""Validate generated data/jobs.json and department classification logic."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from fetch_jobs import FETCHERS, classify_department, fetch_company

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "jobs.json"
ALLOWED_DEPTS = {
    "Finance",
    "FP&A",
    "Accounting",
    "HR",
    "Sales",
    "Marketing",
    "Product",
    "Engineering",
    "Operations",
    "Legal",
    "Customer Support",
    "Other",
}


def test_classifier() -> None:
    cases = [
        ("Senior Software Engineer", "Engineering"),
        ("Product Engineer (Backend)", "Engineering"),
        ("Product Manager - Payments", "Product"),
        ("Senior Product Designer", "Product"),
        ("FP&A Manager", "FP&A"),
        ("Chartered Accountant - Tax", "Accounting"),
        ("Treasury Manager", "Finance"),
        ("People Operations Partner", "HR"),
        ("Senior Legal Counsel", "Legal"),
        ("Customer Support Specialist", "Customer Support"),
        ("Enterprise Account Executive", "Sales"),
        ("Product Marketing Manager", "Marketing"),
        ("Supply Chain Operations Lead", "Operations"),
        ("Visiting Fellow", "Other"),
    ]
    for title, expected in cases:
        got = classify_department(title)
        assert got == expected, f"Expected {expected} for {title!r}, got {got!r}"


def test_data_file() -> None:
    assert DATA_PATH.exists(), f"Missing {DATA_PATH}"
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    ts = data.get("lastCheckedAt")
    assert isinstance(ts, str) and ts, "Missing lastCheckedAt"
    datetime.fromisoformat(ts.replace("Z", "+00:00"))

    companies = data.get("companies")
    assert isinstance(companies, list) and len(companies) >= 40, "Expected at least 40 companies"

    ok_companies = 0
    total_jobs = 0
    for c in companies:
        assert c.get("status") in {"ok", "unavailable"}, f"Invalid status on {c.get('id')}"
        assert c.get("careersUrl", "").startswith("https://"), f"Invalid careersUrl on {c.get('id')}"
        if "lastAttemptStatus" in c:
            assert c.get("lastAttemptStatus") in {"ok", "failed", "unverified"}, f"Invalid lastAttemptStatus on {c.get('id')}"
        if c["status"] == "ok":
            ok_companies += 1
            if "lastSuccessAt" in c and c["lastSuccessAt"]:
                datetime.fromisoformat(str(c["lastSuccessAt"]).replace("Z", "+00:00"))
            jobs = c.get("jobs", [])
            assert c.get("openCount") == len(jobs), f"openCount mismatch on {c.get('id')}"
            total_jobs += len(jobs)
            for j in jobs:
                assert j.get("title"), f"Empty job title in {c.get('id')}"
                assert j.get("url", "").startswith("https://"), f"Invalid job url in {c.get('id')}: {j.get('url')}"
                assert j.get("department") in ALLOWED_DEPTS, f"Invalid dept {j.get('department')}"
                loc = j.get("location", "").lower()
                assert ("bengaluru" in loc or "bangalore" in loc), f"Non-Bengaluru job in {c.get('id')}: {loc}"

    assert ok_companies >= 65, f"Too few OK companies: {ok_companies}"
    assert data.get("totalBengaluruJobs") == total_jobs, "totalBengaluruJobs mismatch"


def test_fallback_preservation() -> None:
    """Verify transient fetch failures keep previously verified jobs intact."""
    import urllib.error

    sample_company = {
        "id": "demo",
        "name": "Demo Co",
        "domain": "demo.example",
        "sector": "SaaS",
        "hq": "Bengaluru",
        "ats": "greenhouse",
        "slug": "demo",
        "careersUrl": "https://demo.example/careers",
        "boardUrl": "https://boards.greenhouse.io/demo",
    }
    prev_ok = {
        "id": "demo",
        "status": "ok",
        "checkedAt": "2026-12-17T00:00:00+00:00",
        "lastSuccessAt": "2026-12-17T00:00:00+00:00",
        "openCount": 1,
        "jobs": [
            {
                "id": "1",
                "title": "Software Engineer",
                "department": "Engineering",
                "location": "Bengaluru",
                "url": "https://demo.example/jobs/1",
                "updatedAt": None,
            }
        ],
    }

    orig = FETCHERS["greenhouse"]
    try:
        def _boom(_slug: str):
            raise urllib.error.URLError("simulated outage")

        FETCHERS["greenhouse"] = _boom
        preserved = fetch_company(sample_company, prev_ok)
        assert preserved["status"] == "ok"
        assert preserved["stale"] is True
        assert preserved["lastAttemptStatus"] == "failed"
        assert preserved["openCount"] == 1
        assert len(preserved["jobs"]) == 1
        assert preserved["lastSuccessAt"] == "2026-12-17T00:00:00+00:00"

        fresh_fail = fetch_company(sample_company, None)
        assert fresh_fail["status"] == "unavailable"
        assert fresh_fail["openCount"] == 0
        assert fresh_fail["lastAttemptStatus"] == "failed"
    finally:
        FETCHERS["greenhouse"] = orig


if __name__ == "__main__":
    test_classifier()
    test_fallback_preservation()
    test_data_file()
    print("All classifier, fallback resilience, and data integrity checks passed.")
