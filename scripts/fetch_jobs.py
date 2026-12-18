#!/usr/bin/env python3
"""
Fetch public Bengaluru startup job listings from rule-compliant public ATS boards.
Zero third-party dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
COMPANIES_PATH = ROOT / "companies.json"
OUTPUT_PATH = ROOT / "data" / "jobs.json"

USER_AGENT = "BengaluruStartupJobs/1.0 (+https://github.com/FinOpsX/bengaluru-startup-jobs)"
BLR_RE = re.compile(r"\b(bengaluru|bangalore)\b", re.IGNORECASE)

# Host-specific polite delays (seconds) respecting robots.txt Crawl-delay & rate limits
HOST_DELAYS = {
    "greenhouse": 0.25,
    "ashby": 0.25,
    "lever": 1.10,  # api.lever.co/robots.txt specifies Crawl-delay: 1
    "kula": 0.35,
    "workable": 1.25,
    "breezy": 0.35,
    "swiggy": 0.35,
    "zerodha": 0.35,
    "jar": 0.35,
    "unverified": 0.0,
}

# Department classification rules matching the UI filter pills:
# Finance, FP&A, Accounting, HR, Sales, Marketing, Product, Engineering,
# Operations, Legal, Customer Support, Other.
DEPARTMENT_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "FP&A",
        re.compile(
            r"\b(fp&a|fpa|financial planning|financial analyst|business finance|strategic finance)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Accounting",
        re.compile(
            r"\b(accountant|accounting|chartered accountant|tax|taxation|gst|audit|auditor|"
            r"accounts payable|accounts receivable|bookkeep|reconciliation|statutory|controller)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Finance",
        re.compile(
            r"\b(finance|financial|treasury|payroll|billing|corporate development|"
            r"investor relations|actuarial|credit risk|underwriter|underwriting|"
            r"asset reporting|portfolio specialist|cfo)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Legal",
        re.compile(
            r"\b(legal|counsel|paralegal|attorney|lawyer|contract manager|company secretary|"
            r"regulatory|law enforcement|privacy officer|dpo|ip counsel)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "HR",
        re.compile(
            r"\b(hr\b|human resources|people ops|people operations|people partner|"
            r"talent acquisition|recruiter|recruiting|recruitment|sourcer|compensation|"
            r"benefits|learning & development|l&d|hrbp|talent partner)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Customer Support",
        re.compile(
            r"\b(customer support|technical support|service desk|helpdesk|help desk|"
            r"customer care|customer experience|cx specialist|chat support|voice support|"
            r"support engineer|support specialist|escalation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Engineering",
        re.compile(
            r"\b("
            r"product engineer|forward deployed.*engineer|solutions engineer|"
            r"integration engineer|field engineer|customer engineer|"
            r"software|engineer|engineering|developer|programmer|sde|sdet|qa|quality assurance|"
            r"devops|sre|site reliability|infrastructure|platform|cloud|kubernetes|"
            r"security|infosec|appsec|soc engineer|secops|cryptograph|"
            r"architect|data scientist|machine learning|deep learning|mlops|"
            r"ai research|applied scientist|research scientist|nlp|llm|genai|"
            r"computer vision|speech|frontend|front-end|backend|back-end|"
            r"full[\s-]?stack|android|ios|mobile|flutter|react|golang|python|java|"
            r"embedded|firmware|hardware|robotics|satellite|astrodynamics|"
            r"opto[\s-]?mechanical|propulsion|avionics|telemetry|rf engineer|"
            r"data engineer|analytics engineer|dba|database|tech lead|"
            r"technical manager|technical program manager|tpm|cto"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Product",
        re.compile(
            r"\b("
            r"product manager|associate product|apm|group product|head of product|"
            r"vp product|director of product|product lead|product owner|"
            r"product designer|ui/ux|ux designer|ui designer|ux researcher|"
            r"design lead|head of design|visual designer|interaction designer|"
            r"product analyst|product research|product strategy|product management"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Marketing",
        re.compile(
            r"\b("
            r"marketing|growth|seo|sem|aeo|content|copywriter|brand|"
            r"public relations|pr manager|communications|communication designer|"
            r"social media|community|events|demand gen|performance marketing|"
            r"product marketing|pmm|developer advocate|devrel|evangelist|"
            r"campaign|creative strategist|video editor|graphic designer|copy|storytell"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Sales",
        re.compile(
            r"\b("
            r"sales|account executive|ae\b|sdr|bdr|business development|"
            r"enterprise business|emerging business|hunting|merchant success|"
            r"partnerships|alliances|revenue|gtm|go[\s-]?to[\s-]?market|"
            r"customer success|account manager|key account|enterprise account|"
            r"pre[\s-]?sales|presales|solutions consultant|merchant acquisition|"
            r"inside sales|field sales|channel|renewal|commercial|deal desk"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Operations",
        re.compile(
            r"\b("
            r"operations|ops\b|supply chain|logistics|procurement|warehouse|"
            r"fleet|inventory|dispatch|compliance|trust & safety|fraud|kyc|aml|"
            r"risk|office manager|workplace|executive assistant|admin|facilities|"
            r"program manager|program associate|chief of staff|strategy|"
            r"business analyst|data analyst|implementation|onboarding|delivery"
            r")\b",
            re.IGNORECASE,
        ),
    ),
]


def classify_department(title: str) -> str:
    """Guess one of the terminal departments from a job title."""
    cleaned = title.strip()
    if not cleaned:
        return "Other"
    for dept, pattern in DEPARTMENT_RULES:
        if pattern.search(cleaned):
            return dept
    return "Other"


def is_bengaluru(text: str) -> bool:
    return bool(text and BLR_RE.search(text))


def http_get(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
        },
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                retry_after = exc.headers.get("Retry-After")
                wait_sec = min(int(retry_after), 6) if (retry_after and retry_after.isdigit()) else 3
                time.sleep(wait_sec)
                continue
            raise
    raise TimeoutError("Request failed after retry")


def normalize_iso(ts: Any) -> str | None:
    if not ts:
        return None
    if isinstance(ts, (int, float)):
        sec = ts / 1000.0 if ts > 1e11 else float(ts)
        return datetime.fromtimestamp(sec, tz=timezone.utc).isoformat()
    s = str(ts).strip()
    return s or None


def fetch_greenhouse(slug: str) -> list[dict[str, Any]]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    data = json.loads(http_get(url))
    jobs = data.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Greenhouse payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        loc = (j.get("location") or {}).get("name") or ""
        if not is_bengaluru(loc):
            continue
        title = (j.get("title") or "").strip()
        job_url = (j.get("absolute_url") or "").strip()
        if not title or not job_url:
            continue
        out.append(
            {
                "id": str(j.get("id", "")),
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("updated_at")),
            }
        )
    return out


def fetch_ashby(slug: str) -> list[dict[str, Any]]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    data = json.loads(http_get(url))
    jobs = data.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Ashby payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        if j.get("isListed") is False:
            continue
        locs = []
        if j.get("location"):
            locs.append(str(j["location"]))
        for sec in j.get("secondaryLocations") or []:
            if isinstance(sec, dict) and sec.get("location"):
                locs.append(str(sec["location"]))
        postal = (j.get("address") or {}).get("postalAddress") or {}
        if postal.get("addressLocality"):
            locs.append(str(postal["addressLocality"]))

        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue

        title = (j.get("title") or "").strip()
        job_url = (j.get("jobUrl") or j.get("applyUrl") or "").strip()
        if not title or not job_url:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": str(j.get("id", "")),
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("publishedAt")),
            }
        )
    return out


def fetch_lever(slug: str) -> list[dict[str, Any]]:
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    jobs = json.loads(http_get(url))
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Lever payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        cats = j.get("categories") or {}
        locs = []
        if cats.get("location"):
            locs.append(str(cats["location"]))
        for al in cats.get("allLocations") or []:
            locs.append(str(al))
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue

        title = (j.get("text") or "").strip()
        job_url = (j.get("hostedUrl") or j.get("applyUrl") or "").strip()
        if not title or not job_url:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": str(j.get("id", "")),
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("createdAt")),
            }
        )
    return out


def extract_json_array(text: str, marker: str) -> list[dict[str, Any]]:
    idx = text.find(marker)
    if idx == -1:
        raise ValueError(f"Marker {marker!r} not found")
    start = text.find("[", idx)
    if start == -1:
        raise ValueError("Array start '[' not found")

    depth = 0
    in_str = False
    esc = False
    for pos in range(start, len(text)):
        ch = text[pos]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return json.loads(text[start : pos + 1])
    raise ValueError("Unterminated JSON array")


def fetch_kula(slug: str) -> list[dict[str, Any]]:
    page_url = f"https://careers.kula.ai/{slug}"
    html_text = http_get(page_url)

    href_map: dict[str, str] = {}
    for m in re.finditer(rf'href="(/{re.escape(slug)}/(\d+)-[^"]+)"', html_text):
        href_map[m.group(2)] = f"https://careers.kula.ai{m.group(1)}"

    unescaped = html_text.replace('\\"', '"').replace("\\\\", "\\")
    jobs = extract_json_array(unescaped, '"jobs":[')

    out: list[dict[str, Any]] = []
    for j in jobs:
        if j.get("listed") is False or j.get("on_career_page") is False:
            continue
        offices = (j.get("ats_job") or {}).get("offices") or []
        locs = []
        for off in offices:
            part = off.get("location") or off.get("city") or ""
            if part:
                locs.append(str(part))
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue

        job_id = str(j.get("id", ""))
        title = (j.get("title") or "").strip()
        job_url = href_map.get(job_id) or page_url
        if not title:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": job_id,
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("launch_at")),
            }
        )
    return out


def fetch_workable(slug: str) -> list[dict[str, Any]]:
    url = f"https://apply.workable.com/api/v1/widget/accounts/{slug}"
    data = json.loads(http_get(url))
    jobs = data.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Workable payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        locs = []
        if j.get("city"):
            locs.append(str(j["city"]))
        for loc_obj in j.get("locations") or []:
            if isinstance(loc_obj, dict):
                s = loc_obj.get("location_str") or loc_obj.get("city") or ""
                if s:
                    locs.append(str(s))
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue

        title = (j.get("title") or "").strip()
        job_url = (j.get("url") or j.get("shortlink") or "").strip()
        if not title or not job_url:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": str(j.get("shortcode", "")),
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("published_on")),
            }
        )
    return out


def fetch_breezy(slug: str) -> list[dict[str, Any]]:
    url = f"https://{slug}.breezy.hr/json"
    jobs = json.loads(http_get(url))
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Breezy payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        loc_obj = j.get("location") or {}
        loc = loc_obj.get("name") or loc_obj.get("city") or ""
        if not is_bengaluru(loc):
            continue

        title = (j.get("name") or "").strip()
        job_url = (j.get("url") or "").strip()
        if not title or not job_url:
            continue
        out.append(
            {
                "id": str(j.get("id", "")),
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("published_date")),
            }
        )
    return out


def fetch_swiggy(_slug: str) -> list[dict[str, Any]]:
    url = "https://careers.swiggy.in/api/jobs.json"
    data = json.loads(http_get(url))
    jobs = data.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Swiggy payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        city = str(j.get("c") or "")
        loc = str(j.get("l") or city)
        if not is_bengaluru(f"{city} {loc}"):
            continue
        title = str(j.get("t") or "").strip()
        job_url = str(j.get("u") or "").strip()
        if not title or not job_url:
            continue
        out.append(
            {
                "id": job_url.rsplit("/", 1)[-1].split("?")[0],
                "title": title,
                "department": classify_department(title),
                "location": loc or city,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("d")),
            }
        )
    return out


def fetch_zerodha(_slug: str) -> list[dict[str, Any]]:
    url = "https://careers.zerodha.com/api/jobs"
    data = json.loads(http_get(url))
    jobs = data.get("data")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Zerodha payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        loc = str(j.get("location") or "")
        if not is_bengaluru(loc):
            continue
        title = str(j.get("job_title") or "").strip()
        if not title:
            continue
        out.append(
            {
                "id": str(j.get("name") or title),
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": "https://careers.zerodha.com/#job-openings",
                "updatedAt": None,
            }
        )
    return out


def fetch_jar(_slug: str) -> list[dict[str, Any]]:
    page_url = "https://www.myjar.app/careers"
    page_html = http_get(page_url)
    pattern = re.compile(
        r'<div[^>]*data-department="([^"]*)"[^>]*>.*?<div[^>]*class="[^"]*font-bold[^"]*"[^>]*>(.*?)</div>'
        r'(.*?)<a[^>]*href="(https://changejar\.applytojob\.com/apply/[^"]+)"',
        re.DOTALL | re.IGNORECASE,
    )

    out: list[dict[str, Any]] = []
    for m in pattern.finditer(page_html):
        title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        meta_text = html.unescape(re.sub(r"<[^>]+>", " ", m.group(3)))
        job_url = m.group(4).strip()
        if not is_bengaluru(meta_text):
            continue
        if not title or not job_url:
            continue
        out.append(
            {
                "id": job_url.rsplit("/", 1)[-1],
                "title": title,
                "department": classify_department(title),
                "location": "Bengaluru",
                "url": job_url,
                "updatedAt": None,
            }
        )
    return out


FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "ashby": fetch_ashby,
    "lever": fetch_lever,
    "kula": fetch_kula,
    "workable": fetch_workable,
    "breezy": fetch_breezy,
    "swiggy": fetch_swiggy,
    "zerodha": fetch_zerodha,
    "jar": fetch_jar,
}


def fetch_company(company: dict[str, Any]) -> dict[str, Any]:
    ats = company["ats"]
    slug = company["slug"]
    checked_at = datetime.now(timezone.utc).isoformat()

    if ats == "unverified":
        return {
            **company,
            "status": "unavailable",
            "error": "No open public ATS API verified for automated checks; visit official careers page directly.",
            "checkedAt": checked_at,
            "openCount": 0,
            "jobs": [],
        }

    fetcher = FETCHERS.get(ats)
    if not fetcher:
        return {
            **company,
            "status": "unavailable",
            "error": f"Unsupported ATS: {ats}",
            "checkedAt": checked_at,
            "openCount": 0,
            "jobs": [],
        }

    try:
        jobs = fetcher(slug)
        seen: set[tuple[str, str]] = set()
        unique_jobs: list[dict[str, Any]] = []
        for job in jobs:
            key = (job["title"], job["url"])
            if key not in seen:
                seen.add(key)
                unique_jobs.append(job)
        return {
            **company,
            "status": "ok",
            "error": None,
            "checkedAt": checked_at,
            "openCount": len(unique_jobs),
            "jobs": unique_jobs,
        }
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return {
            **company,
            "status": "unavailable",
            "error": str(exc)[:200],
            "checkedAt": checked_at,
            "openCount": 0,
            "jobs": [],
        }


def main() -> int:
    companies = json.loads(COMPANIES_PATH.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []

    for idx, company in enumerate(companies, start=1):
        res = fetch_company(company)
        results.append(res)
        status_label = f"{res['openCount']} BLR jobs" if res["status"] == "ok" else f"UNAVAILABLE ({res['error']})"
        print(f"[{idx}/{len(companies)}] {company['name']} ({company['ats']}/{company['slug']}): {status_label}")
        delay = HOST_DELAYS.get(company["ats"], 0.35)
        if delay > 0:
            time.sleep(delay)

    ok_count = sum(1 for r in results if r["status"] == "ok")
    unavailable_count = len(results) - ok_count
    total_jobs = sum(r["openCount"] for r in results if r["status"] == "ok")

    payload = {
        "schemaVersion": 1,
        "lastCheckedAt": datetime.now(timezone.utc).isoformat(),
        "totalCompanies": len(results),
        "availableCompanies": ok_count,
        "unavailableCompanies": unavailable_count,
        "totalBengaluruJobs": total_jobs,
        "companies": results,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nWrote {OUTPUT_PATH}: {ok_count}/{len(results)} boards OK, {total_jobs} total Bengaluru jobs.")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
