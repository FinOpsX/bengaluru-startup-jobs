#!/usr/bin/env python3
"""
Fetch public Bengaluru startup job listings from rule-compliant public ATS boards.
Zero third-party dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
COMPANIES_PATH = ROOT / "companies.json"
OUTPUT_PATH = ROOT / "data" / "jobs.json"

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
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
    "workday": 0.45,
    "keka": 0.35,
    "mynexthire": 0.40,
    "trakstar": 0.40,
    "freshteam": 0.40,
    "zwayam": 0.40,
    "gem": 0.35,
    "zoho_rss": 0.35,
    "cred": 0.35,
    "phonepe": 0.35,
    "zetwerk": 0.35,
    "shadowfax": 0.35,
    "dezerv": 0.35,
    "juspay": 0.35,
    "agnikul": 0.35,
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


def _http_request(
    url: str,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 25,
) -> str:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/html, application/xml;q=0.9, */*;q=0.8",
    }
    if headers:
        req_headers.update(headers)
    last_exc: Exception | None = None
    for attempt in range(3):
        req = urllib.request.Request(url, data=data, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                wait_sec = min(int(retry_after), 8) if (retry_after and retry_after.isdigit()) else (2 ** (attempt + 1))
                time.sleep(wait_sec)
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue
            raise
    if last_exc:
        raise last_exc
    raise TimeoutError("Request failed after retries")


def http_get(url: str, headers: dict[str, str] | None = None, timeout: int = 25) -> str:
    return _http_request(url, data=None, headers=headers, timeout=timeout)


def http_post_json(
    url: str, payload: dict[str, Any], headers: dict[str, str] | None = None, timeout: int = 25
) -> str:
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    return _http_request(url, data=json.dumps(payload).encode("utf-8"), headers=merged, timeout=timeout)


def http_post_multipart(
    url: str, fields: list[tuple[str, str]], headers: dict[str, str] | None = None, timeout: int = 25
) -> str:
    boundary = f"----BSJobs{uuid.uuid4().hex}"
    body_parts = []
    for name, value in fields:
        body_parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n')
    body_parts.append(f"--{boundary}--\r\n")
    merged = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if headers:
        merged.update(headers)
    return _http_request(url, data="".join(body_parts).encode("utf-8"), headers=merged, timeout=timeout)


def clean_html_text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def normalize_iso(ts: Any) -> str | None:
    if not ts:
        return None
    if isinstance(ts, (int, float)):
        sec = ts / 1000.0 if ts > 1e11 else float(ts)
        return datetime.fromtimestamp(sec, tz=timezone.utc).isoformat()
    s = str(ts).strip()
    m = re.match(r"^/Date\((\d+)\)/$", s)
    if m:
        sec = int(m.group(1)) / 1000.0
        return datetime.fromtimestamp(sec, tz=timezone.utc).isoformat()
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


def fetch_workday(slug: str) -> list[dict[str, Any]]:
    parts = [p.strip() for p in slug.split("|")]
    if len(parts) != 3:
        raise ValueError(f"Expected host|tenant|board slug, got {slug!r}")
    host, tenant, board = parts
    api_url = f"https://{host}/wday/cxs/{tenant}/{board}/jobs"
    headers = {
        "Origin": f"https://{host}",
        "Referer": f"https://{host}/{board}",
    }

    out: list[dict[str, Any]] = []
    offset = 0
    limit = 20
    total = None
    for _ in range(25):
        data = json.loads(
            http_post_json(
                api_url,
                {"appliedFacets": {}, "limit": limit, "offset": offset, "searchText": ""},
                headers=headers,
            )
        )
        postings = data.get("jobPostings")
        if not isinstance(postings, list):
            raise ValueError("Unexpected Workday payload")
        if total is None:
            total = int(data.get("total") or 0)
        if not postings:
            break
        for j in postings:
            loc = str(j.get("locationsText") or "")
            ext = str(j.get("externalPath") or "")
            if not is_bengaluru(f"{loc} {ext}"):
                continue
            title = str(j.get("title") or "").strip()
            if not title or not ext:
                continue
            req_id = ""
            for bf in j.get("bulletFields") or []:
                if isinstance(bf, str) and bf.strip():
                    req_id = bf.strip()
                    break
            out.append(
                {
                    "id": req_id or ext.rsplit("/", 1)[-1],
                    "title": title,
                    "department": classify_department(title),
                    "location": loc or "Bengaluru",
                    "url": f"https://{host}/{board}{ext}",
                    "updatedAt": None,
                }
            )
        offset += len(postings)
        if offset >= total:
            break
        time.sleep(0.2)
    return out


def fetch_keka(slug: str) -> list[dict[str, Any]]:
    url = f"https://{slug}.keka.com/careers/api/embedjobs/default/active/jobs"
    raw = http_get(url)
    jobs = json.loads(raw)
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Keka payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        locs = []
        for k in ("location", "city", "workLocation", "jobLocation"):
            v = j.get(k)
            if isinstance(v, str) and v.strip():
                locs.append(v.strip())
        for jl in j.get("jobLocations") or []:
            if isinstance(jl, dict):
                parts = [str(jl.get(k) or "").strip() for k in ("city", "state", "countryName", "name")]
                joined = ", ".join(p for p in parts if p)
                if joined:
                    locs.append(joined)
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue
        title = str(j.get("title") or j.get("jobTitle") or "").strip()
        job_id = str(j.get("id") or "").strip()
        if not title or not job_id:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": job_id,
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": f"https://{slug}.keka.com/careers/jobdetails/{job_id}",
                "updatedAt": normalize_iso(j.get("publishedDate") or j.get("createdDate")),
            }
        )
    return out


def fetch_mynexthire(slug: str) -> list[dict[str, Any]]:
    url = f"https://{slug}.mynexthire.com/employer/careers/reqlist/get"
    headers = {
        "Origin": f"https://{slug}.mynexthire.com",
        "Referer": f"https://{slug}.mynexthire.com/employer/jobs/careers",
    }
    out: list[dict[str, Any]] = []
    offset = 0
    limit = 200
    for _ in range(10):
        data = json.loads(
            http_post_json(
                url,
                {"source": "careers", "code": "", "filterBy": {}, "searchBy": "", "offset": offset, "limit": limit},
                headers=headers,
            )
        )
        reqs = data.get("reqDetailsBOList")
        if not isinstance(reqs, list):
            raise ValueError("Unexpected MyNextHire payload")
        if not reqs:
            break
        for j in reqs:
            locs = [
                str(j.get("location") or "").strip(),
                str(j.get("city") or "").strip(),
                str(j.get("locationAddress") or "").strip(),
            ]
            loc_joined = " | ".join(p for p in dict.fromkeys(locs) if p)
            if not is_bengaluru(loc_joined):
                continue
            title = str(j.get("reqTitle") or "").strip()
            req_id = j.get("reqId")
            if not title or not req_id:
                continue
            display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
            out.append(
                {
                    "id": str(req_id),
                    "title": title,
                    "department": classify_department(title),
                    "location": display_loc,
                    "url": f"https://{slug}.jobs.mynexthire.io/careers/jd?reqId={req_id}",
                    "updatedAt": normalize_iso(j.get("createdOn") or j.get("modifiedOn")),
                }
            )
        if len(reqs) < limit:
            break
        offset += len(reqs)
        time.sleep(0.2)
    return out


def fetch_trakstar(slug: str) -> list[dict[str, Any]]:
    page_url = f"https://{slug}.hire.trakstar.com/"
    page_html = http_get(page_url)
    if "trakstar" not in page_html.lower() and "js-careers-page-job-list-item" not in page_html:
        raise ValueError("Unexpected Trakstar HTML payload")

    starts = [m.start() for m in re.finditer(r'class="[^"]*js-careers-page-job-list-item[^"]*"', page_html)]
    out: list[dict[str, Any]] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(page_html)
        block = page_html[max(0, start - 120) : end]
        href_m = re.search(r'href="(/jobs/[^"]+)"', block)
        title_m = re.search(r'class="[^"]*js-job-list-opening-name[^"]*"[^>]*>(.*?)</h3>', block, re.DOTALL | re.IGNORECASE)
        loc_m = re.search(r'class="[^"]*js-job-list-opening-loc[^"]*"[^>]*>(.*?)</div>', block, re.DOTALL | re.IGNORECASE)
        if not href_m or not title_m:
            continue
        loc = clean_html_text(loc_m.group(1)) if loc_m else ""
        if not is_bengaluru(loc):
            continue
        title = clean_html_text(title_m.group(1))
        href = href_m.group(1).strip()
        if not title or not href:
            continue
        out.append(
            {
                "id": href.strip("/").rsplit("/", 1)[-1],
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": f"https://{slug}.hire.trakstar.com{href}",
                "updatedAt": None,
            }
        )
    return out


def fetch_freshteam(slug: str) -> list[dict[str, Any]]:
    page_url = f"https://{slug}.freshteam.com/jobs"
    page_html = http_get(page_url)
    lower = page_html.lower()
    if "freshteam" not in lower and "job-list" not in lower and "no jobs found" not in lower:
        raise ValueError("Unexpected Freshteam HTML payload")

    out: list[dict[str, Any]] = []
    for m in re.finditer(r'<li[^>]*class="[^"]*heading[^"]*"[^>]*>(.*?)</li>', page_html, re.DOTALL | re.IGNORECASE):
        block = m.group(1)
        title_m = re.search(r'<a[^>]*href="(/jobs/[^"]+)"[^>]*class="[^"]*job-title[^"]*"[^>]*>(.*?)</a>', block, re.DOTALL | re.IGNORECASE)
        if not title_m:
            title_m = re.search(r'<a[^>]*class="[^"]*job-title[^"]*"[^>]*href="(/jobs/[^"]+)"[^>]*>(.*?)</a>', block, re.DOTALL | re.IGNORECASE)
        loc_m = re.search(r'class="[^"]*location-info[^"]*"[^>]*>(.*?)</a>', block, re.DOTALL | re.IGNORECASE)
        if not title_m:
            continue
        loc = clean_html_text(loc_m.group(1)) if loc_m else ""
        if not is_bengaluru(loc):
            continue
        title = clean_html_text(title_m.group(2))
        href = title_m.group(1).strip()
        if not title or not href:
            continue
        out.append(
            {
                "id": href.strip("/").split("/")[1] if "/" in href.strip("/") else href,
                "title": title,
                "department": classify_department(title),
                "location": re.sub(r"\s*(Full Time|Part Time|Contract|Intern)\s*$", "", loc, flags=re.IGNORECASE).strip() or "Bengaluru",
                "url": f"https://{slug}.freshteam.com{href}",
                "updatedAt": None,
            }
        )
    return out


def fetch_zwayam(slug: str) -> list[dict[str, Any]]:
    parts = [p.strip() for p in slug.split("|")]
    if len(parts) != 3:
        raise ValueError(f"Expected domain|companyId|jobPathPrefix slug, got {slug!r}")
    domain, company_id, job_prefix = parts

    tenant_meta = json.loads(http_get(f"https://public.zwayam.com/tenant_management/tenant/group?domain_name={domain}"))
    tenant_group = str(((tenant_meta.get("data") or {}).get("tenantGroup")) or "G1")

    headers = {
        "TenantGroupId": tenant_group,
        "Origin": f"https://{domain}",
        "Referer": f"https://{domain}/",
    }

    out: list[dict[str, Any]] = []
    start = 0
    total = None
    for _ in range(30):
        filter_cri = json.dumps(
            {
                "paginationStartNo": start,
                "selectedCall": "sort",
                "sortCriteria": {"name": "modifiedDate", "isAscending": False},
            }
        )
        payload = json.loads(
            http_post_multipart(
                "https://public.zwayam.com/jobs/search",
                [("filterCri", filter_cri), ("companyId", company_id), ("domain", domain)],
                headers=headers,
            )
        )
        data = payload.get("data") or {}
        items = data.get("data")
        if not isinstance(items, list):
            raise ValueError("Unexpected Zwayam payload")
        if total is None:
            total = int(data.get("totalCount") or 0)
        if not items:
            break
        for it in items:
            s = it.get("_source") or {}
            locs: list[str] = []
            raw_loc = s.get("location")
            if isinstance(raw_loc, list):
                locs.extend(str(x).strip() for x in raw_loc if x)
            elif raw_loc:
                locs.append(str(raw_loc).strip())
            if s.get("officeLocation"):
                locs.append(str(s["officeLocation"]).strip())
            loc_joined = " | ".join(dict.fromkeys(locs))
            if not is_bengaluru(loc_joined):
                continue
            title = str(s.get("jobTitle") or "").strip()
            job_url_slug = str(s.get("jobUrl") or "").strip()
            if not title or not job_url_slug:
                continue
            display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
            out.append(
                {
                    "id": str(s.get("id") or s.get("jobId") or job_url_slug),
                    "title": title,
                    "department": classify_department(title),
                    "location": display_loc,
                    "url": f"https://{domain}{job_prefix}{job_url_slug}",
                    "updatedAt": normalize_iso(s.get("modifiedDate") or s.get("createdDate")),
                }
            )
        start += len(items)
        if start >= total:
            break
        time.sleep(0.2)
    return out


def fetch_gem(slug: str) -> list[dict[str, Any]]:
    url = f"https://api.gem.com/job_board/v0/{slug}/job_posts/"
    jobs = json.loads(http_get(url))
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Gem payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        locs = []
        loc_obj = j.get("location")
        if isinstance(loc_obj, dict) and loc_obj.get("name"):
            locs.append(str(loc_obj["name"]))
        elif isinstance(loc_obj, str) and loc_obj:
            locs.append(loc_obj)
        for item in j.get("locations") or []:
            if isinstance(item, dict) and item.get("name"):
                locs.append(str(item["name"]))
        title = str(j.get("title") or "").strip()
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(f"{loc_joined} {title}"):
            continue
        job_url = str(j.get("absolute_url") or "").strip()
        if not title or not job_url:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined or "Bengaluru")
        out.append(
            {
                "id": str(j.get("id") or ""),
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("updated_at") or j.get("created_at")),
            }
        )
    return out


def fetch_zoho_rss(domain: str) -> list[dict[str, Any]]:
    url = f"https://{domain}/jobs/Careers/rss"
    xml_text = http_get(url)
    root = ET.fromstring(xml_text)
    channel = root.find("channel")
    if channel is None:
        raise ValueError("Unexpected Zoho Recruit RSS payload")

    out: list[dict[str, Any]] = []
    for item in channel.findall("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = clean_html_text(item.findtext("description") or "")
        if not is_bengaluru(f"{title} {desc}"):
            continue
        if not title or not link:
            continue
        out.append(
            {
                "id": (item.findtext("guid") or link).strip(),
                "title": title,
                "department": classify_department(title),
                "location": "Bengaluru",
                "url": link,
                "updatedAt": None,
            }
        )
    return out


def fetch_cred(_slug: str) -> list[dict[str, Any]]:
    url = "https://kong-web-prod.dreamplug.in/lever-jobs-api/v1/jobs"
    payload = json.loads(http_get(url))
    jobs = payload.get("data")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected CRED jobs payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        if j.get("state") and j.get("state") != "published":
            continue
        cats = j.get("categories") or {}
        locs = [str(cats["location"])] if cats.get("location") else []
        for al in cats.get("allLocations") or []:
            locs.append(str(al))
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue
        title = str(j.get("text") or "").strip()
        urls = j.get("urls") or {}
        job_url = str(urls.get("show") or urls.get("apply") or "").strip()
        if not title or not job_url:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": str(j.get("id") or ""),
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("createdAt")),
            }
        )
    return out


def fetch_phonepe(_slug: str) -> list[dict[str, Any]]:
    url = "https://www.phonepe.com/apollo/job-postings/latest.json"
    payload = json.loads(http_get(url))
    jobs = payload.get("results")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected PhonePe jobs payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        if j.get("status") != "PUBLIC":
            continue
        loc = str(j.get("location") or "").strip()
        if not is_bengaluru(loc):
            continue
        title = str(j.get("title") or "").strip()
        job_url = str(j.get("applyUrl") or "").strip()
        if not title or not job_url.startswith("https://"):
            continue
        out.append(
            {
                "id": job_url.rsplit("/", 1)[-1],
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("updatedAt")),
            }
        )
    return out


def fetch_zetwerk(_slug: str) -> list[dict[str, Any]]:
    page_url = "https://www.zetwerk.com/careers/"
    page_html = http_get(page_url)
    if "job-listing" not in page_html or "sensehq.com" not in page_html:
        raise ValueError("Unexpected Zetwerk careers HTML")

    starts = [m.start() for m in re.finditer(r'<div[^>]*class="[^"]*job-listing[^"]*"', page_html)]
    out: list[dict[str, Any]] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(page_html)
        block = page_html[start:end]
        title_m = re.search(r'<h3[^>]*class="[^"]*job-title[^"]*"[^>]*>(.*?)</h3>', block, re.DOTALL | re.IGNORECASE)
        loc_m = re.search(r'<p[^>]*class="[^"]*job-location[^"]*"[^>]*>(.*?)</p>', block, re.DOTALL | re.IGNORECASE)
        url_m = re.search(r'href="(https://zetwerk\.sensehq\.com/careers/jobs/[^"]+)"', block)
        if not title_m or not url_m:
            continue
        loc = clean_html_text(loc_m.group(1)) if loc_m else ""
        if not is_bengaluru(loc):
            continue
        title = clean_html_text(title_m.group(1))
        job_url = url_m.group(1).strip()
        if not title or not job_url:
            continue
        out.append(
            {
                "id": job_url.rsplit("/", 1)[-1],
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": job_url,
                "updatedAt": None,
            }
        )
    return out


def fetch_shadowfax(_slug: str) -> list[dict[str, Any]]:
    url = "https://website-backend.shadowfax.in/api/shadowfax/careers/listofopenings"
    payload = json.loads(http_get(url))
    items = payload.get("response")
    if not isinstance(items, list):
        raise ValueError("Unexpected Shadowfax payload")

    out: list[dict[str, Any]] = []
    for j in items:
        if not isinstance(j, dict):
            continue
        loc = str(j.get("location") or j.get("city") or "").strip()
        if not is_bengaluru(loc):
            continue
        title = str(j.get("title") or j.get("jobTitle") or j.get("name") or "").strip()
        job_url = str(j.get("url") or j.get("applyUrl") or "https://www.shadowfax.in/careers").strip()
        if not title:
            continue
        out.append(
            {
                "id": str(j.get("id") or title),
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": job_url,
                "updatedAt": normalize_iso(j.get("updatedAt") or j.get("createdAt")),
            }
        )
    return out


def fetch_dezerv(_slug: str) -> list[dict[str, Any]]:
    url = "https://nexus.dezerv.in/app-server/v1/job-postings?sourceId=1&limit=500"
    payload = json.loads(http_get(url))
    if not payload.get("success") or not isinstance(payload.get("data"), list):
        raise ValueError("Unexpected Dezerv payload")

    out: list[dict[str, Any]] = []
    for j in payload["data"]:
        locs = []
        for raw in j.get("officeLocationNames") or []:
            if isinstance(raw, str) and raw.strip():
                locs.append(raw.strip())
            elif isinstance(raw, dict):
                s = str(raw.get("name") or raw.get("city") or raw.get("location") or "").strip()
                if s:
                    locs.append(s)
        loc_joined = " | ".join(dict.fromkeys(locs))
        if not is_bengaluru(loc_joined):
            continue
        title = str(j.get("requisitionTitle") or "").strip()
        job_id = str(j.get("id") or "").strip()
        job_url = str(j.get("jobDetailUrl") or (f"https://scout.dezerv.in/careers/jobs/{job_id}?utm_source=careers&org=dezerv" if job_id else "")).strip()
        if not title or not job_url:
            continue
        display_loc = next((l for l in locs if is_bengaluru(l)), loc_joined)
        out.append(
            {
                "id": job_id,
                "title": title,
                "department": classify_department(title),
                "location": display_loc,
                "url": job_url,
                "updatedAt": None,
            }
        )
    return out


def fetch_juspay(_slug: str) -> list[dict[str, Any]]:
    url = "https://joinus.juspay.in/api/careerJobOpening?limit=1000"
    payload = json.loads(http_get(url))
    jobs = payload.get("allJobs")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Juspay payload")

    out: list[dict[str, Any]] = []
    for j in jobs:
        if j.get("open") is False:
            continue
        loc = str(j.get("job_location") or "").strip()
        if not is_bengaluru(loc):
            continue
        title = str(j.get("job_title") or "").strip()
        job_id = str(j.get("job_id") or "").strip()
        if not title or not job_id:
            continue
        raw_link = str(j.get("link") or "").strip()
        if raw_link.startswith("https://"):
            job_url = raw_link
        elif raw_link.startswith("/"):
            job_url = f"https://joinus.juspay.in{raw_link}"
        else:
            job_url = f"https://joinus.juspay.in/careers/{job_id}"
        out.append(
            {
                "id": job_id,
                "title": title,
                "department": classify_department(title),
                "location": loc,
                "url": job_url,
                "updatedAt": None,
            }
        )
    return out


def fetch_agnikul(_slug: str) -> list[dict[str, Any]]:
    url = "https://agnikul.in/careers/"
    page_html = http_get(url)
    start = page_html.find("Job Openings")
    if start == -1:
        raise ValueError("Job Openings section not found on Agnikul careers page")
    end = page_html.find("To apply, send a mail", start)
    section = page_html[start : end if end != -1 else start + 45000]

    headings = list(re.finditer(r'<h2[^>]*class="[^"]*elementor-heading-title[^"]*"[^>]*>(.*?)</h2>', section, re.DOTALL | re.IGNORECASE))
    out: list[dict[str, Any]] = []
    for i, m in enumerate(headings):
        title = clean_html_text(m.group(1))
        if not title or title.lower() == "job openings":
            continue
        b_end = headings[i + 1].start() if i + 1 < len(headings) else len(section)
        block_text = clean_html_text(section[m.end() : b_end])
        if not is_bengaluru(block_text):
            continue
        out.append(
            {
                "id": re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-"),
                "title": title,
                "department": classify_department(title),
                "location": "Bengaluru",
                "url": url,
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
    "workday": fetch_workday,
    "keka": fetch_keka,
    "mynexthire": fetch_mynexthire,
    "trakstar": fetch_trakstar,
    "freshteam": fetch_freshteam,
    "zwayam": fetch_zwayam,
    "gem": fetch_gem,
    "zoho_rss": fetch_zoho_rss,
    "cred": fetch_cred,
    "phonepe": fetch_phonepe,
    "zetwerk": fetch_zetwerk,
    "shadowfax": fetch_shadowfax,
    "dezerv": fetch_dezerv,
    "juspay": fetch_juspay,
    "agnikul": fetch_agnikul,
}


def fetch_company(company: dict[str, Any], prev_entry: dict[str, Any] | None = None) -> dict[str, Any]:
    ats = company["ats"]
    slug = company["slug"]
    checked_at = datetime.now(timezone.utc).isoformat()
    base = {k: v for k, v in company.items() if k != "unavailableReason"}

    if ats == "unverified":
        reason = company.get(
            "unavailableReason",
            "No open public ATS API verified for automated checks; visit official careers page directly.",
        )
        return {
            **base,
            "status": "unavailable",
            "error": reason,
            "checkedAt": checked_at,
            "lastSuccessAt": None,
            "lastAttemptStatus": "unverified",
            "stale": False,
            "openCount": 0,
            "jobs": [],
        }

    fetcher = FETCHERS.get(ats)
    if not fetcher:
        return {
            **base,
            "status": "unavailable",
            "error": f"Unsupported ATS: {ats}",
            "checkedAt": checked_at,
            "lastSuccessAt": prev_entry.get("lastSuccessAt") if prev_entry else None,
            "lastAttemptStatus": "failed",
            "stale": False,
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
            **base,
            "status": "ok",
            "error": None,
            "checkedAt": checked_at,
            "lastSuccessAt": checked_at,
            "lastAttemptStatus": "ok",
            "stale": False,
            "openCount": len(unique_jobs),
            "jobs": unique_jobs,
        }
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, ET.ParseError) as exc:
        err_msg = str(exc)[:200]
        if prev_entry and prev_entry.get("status") == "ok" and isinstance(prev_entry.get("jobs"), list):
            return {
                **base,
                "status": "ok",
                "error": f"Refresh failed; serving last verified data ({err_msg})",
                "checkedAt": checked_at,
                "lastSuccessAt": prev_entry.get("lastSuccessAt") or prev_entry.get("checkedAt"),
                "lastAttemptStatus": "failed",
                "stale": True,
                "openCount": len(prev_entry["jobs"]),
                "jobs": prev_entry["jobs"],
            }
        return {
            **base,
            "status": "unavailable",
            "error": err_msg,
            "checkedAt": checked_at,
            "lastSuccessAt": prev_entry.get("lastSuccessAt") if prev_entry else None,
            "lastAttemptStatus": "failed",
            "stale": False,
            "openCount": 0,
            "jobs": [],
        }


def write_step_summary(results: list[dict[str, Any]], total_jobs: int) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    hiring = [r for r in results if r["status"] == "ok" and r["openCount"] > 0]
    zero = [r for r in results if r["status"] == "ok" and r["openCount"] == 0]
    failed = [r for r in results if r.get("lastAttemptStatus") == "failed"]
    unavail = [r for r in results if r["status"] == "unavailable"]

    lines = [
        "## Bengaluru Startup Jobs — Daily Refresh Summary",
        "",
        f"- **Total companies tracked:** {len(results)}",
        f"- **Verified hiring (open > 0):** {len(hiring)}",
        f"- **Verified 0 open Bengaluru jobs:** {len(zero)}",
        f"- **Data unavailable / blocked:** {len(unavail)}",
        f"- **Total verified Bengaluru vacancies:** {total_jobs}",
        f"- **Fetch errors this run:** {len(failed)}",
        "",
    ]
    if failed:
        lines.append("### Fetch Failures / Cached Fallbacks")
        for r in failed:
            lines.append(f"- **{r['name']}** (`{r['ats']}/{r['slug']}`): {r.get('error')}")
        lines.append("")
    if zero:
        lines.append("### Verified 0 Bengaluru Jobs")
        lines.append(", ".join(f"{r['name']}" for r in zero))
        lines.append("")

    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    companies = json.loads(COMPANIES_PATH.read_text(encoding="utf-8"))
    prev_by_id: dict[str, dict[str, Any]] = {}
    if OUTPUT_PATH.exists():
        try:
            prev_payload = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            for item in prev_payload.get("companies") or []:
                if isinstance(item, dict) and item.get("id"):
                    prev_by_id[item["id"]] = item
        except (ValueError, OSError):
            pass

    results: list[dict[str, Any]] = []
    for idx, company in enumerate(companies, start=1):
        res = fetch_company(company, prev_by_id.get(company["id"]))
        results.append(res)
        if res["status"] == "ok" and res.get("stale"):
            status_label = f"{res['openCount']} BLR jobs (STALE/CACHED: {res['error']})"
        elif res["status"] == "ok":
            status_label = f"{res['openCount']} BLR jobs"
        else:
            status_label = f"UNAVAILABLE ({res['error']})"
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
    write_step_summary(results, total_jobs)
    print(f"\nWrote {OUTPUT_PATH}: {ok_count}/{len(results)} boards OK, {total_jobs} total Bengaluru jobs.")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
