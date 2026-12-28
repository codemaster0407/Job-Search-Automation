"""
LinkedIn job-search tracker (stage 0 of the trusted job filter).

Browser workflow (run via BrowserOS neo / logged-in session, NEVER auto-apply):
1. Build the search URL with build_search_url() and open it in a tab.
2. Walk the listing; open each posting and expand "See more" to get the
   full description text.
3. Skip postings whose company+role already exists in
   job_applications.csv or a jobs_csv/<Company>/ folder (including dated
   copies like <Company>_2026-01-02) -- see already_applied().
4. Save each posting via append_postings() into search_results/<query_id>.json
5. Feed each saved description into job_search.extraction.extract_and_verify(),
   then the deterministic Python filter.

The tracker itself never applies to jobs. The user applies manually.
"""
import csv
import json
import re
import time
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRACKER_CSV = REPO_ROOT / "job_applications.csv"
RESULTS_DIR = Path(__file__).resolve().parent / "search_results"

# LinkedIn f_TPR posting-age filter codes (seconds). Use these to narrow the
# search at the source. NOTE: this is a fast path only -- the Job ID gate in
# companies.is_new_posting() remains the authoritative dedup, because
# reposts/refreshes and ATS pages without time filters can still surface
# previously seen jobs.
TIME_FILTERS = {
    "24h": "r86400",
    "week": "r604800",
    "month": "r2592000",
}

# geoId values for LinkedIn search URLs (discover more via the URL bar when
# you apply a location filter manually once)
GEO_IDS = {
    "UK": "90009650",      # United Kingdom
    "INDIA": "102713980",  # India
    "LONDON": "101457467",
    "BENGALURU": "102713685",
    "HYDERABAD": "102713725",
    "REMOTE": "92000000",
}


def build_search_url(keywords: str, geo: str = "UK", experience_levels=None,
                     posted_within: str | None = None) -> str:
    """Build a LinkedIn jobs search URL.

    experience_levels: list from {"1" internship, "2" entry, "3" associate,
    "4" mid-senior, "5" director, "6" executive} (LinkedIn f_E codes).
    posted_within: None | "24h" | "week" | "month" (LinkedIn f_TPR codes).
    """
    from urllib.parse import urlencode
    params = {"keywords": keywords, "geoId": GEO_IDS.get(geo.upper(), geo)}
    url = "https://www.linkedin.com/jobs/search-results/?" + urlencode(params)
    filters = []
    if experience_levels:
        filters.append("f_E=" + ",".join(experience_levels))
    if posted_within:
        code = TIME_FILTERS.get(posted_within)
        if code is None:
            raise ValueError(f"posted_within must be one of {list(TIME_FILTERS)}")
        filters.append(f"f_TPR={code}")
    if filters:
        url += "&" + "&".join(filters)
    return url


_AGO_RE = re.compile(r"(\d+)\s*(minute|hour|day|week|month)s?\s+ago", re.I)


def posted_within_days(age_text: str | None, days: int = 1) -> bool | None:
    """Parse a relative 'posted X ago' string and check the age.

    Returns True/False, or None when the age is unknown (e.g. ATS shows no
    date) -- callers should treat None as 'keep' and let the Job ID gate
    handle dedup, never drop jobs on unknown age.
    """
    if not age_text:
        return None
    m = _AGO_RE.search(age_text)
    if not m:
        if re.search(r"today|just posted|new", age_text, re.I):
            return True
        return None
    value, unit = int(m.group(1)), m.group(2).lower()
    hours = {"minute": 0, "hour": value, "day": value * 24,
             "week": value * 24 * 7, "month": value * 24 * 30}[unit]
    return hours <= days * 24


def already_applied(company: str, role: str) -> bool:
    """True if company+role was already applied to or generated before."""
    if TRACKER_CSV.exists():
        with open(TRACKER_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("company", "").strip().lower() == company.strip().lower() \
                        and row.get("role", "").strip().lower() == role.strip().lower():
                    return True
    jobs_dir = REPO_ROOT / "jobs_csv"
    if jobs_dir.exists():
        base = f"{company}_{date.today().isoformat()}"
        for d in jobs_dir.iterdir():
            if d.is_dir() and (d.name.lower().startswith(company.lower())):
                return True
    return False


def append_postings(query_id: str, postings: list[dict]) -> Path:
    """Persist scraped postings. Each dict: company, role, location, url,
    description. Deduplicates within the file; writes dated copies on re-run."""
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{_slug(query_id)}.json"
    existing = []
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
    seen = {(p["company"].lower(), p["role"].lower()) for p in existing}
    added = 0
    for p in postings:
        key = (p["company"].lower(), p["role"].lower())
        if key not in seen:
            p["scraped_at"] = time.strftime("%Y-%m-%d %H:%M")
            existing.append(p)
            seen.add(key)
            added += 1
    path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    print(f"[tracker] {query_id}: +{added} new, {len(existing)} total -> {path}")
    return path


def load_postings(query_id: str) -> list[dict]:
    path = RESULTS_DIR / f"{_slug(query_id)}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60]


MATCHES_CSV = RESULTS_DIR.parent / "job_matches.csv"
MATCH_FIELDS = ["search_date", "searched_at", "company", "role", "location",
                "job_id", "url", "experience_years_min", "experience_years_max",
                "match_confidence", "source"]


def append_matches(matches: list[dict], csv_path: Path = MATCHES_CSV) -> Path:
    """Append filter-passing jobs to job_matches.csv with the search date.

    Each match dict needs at least company, role, url; optional keys fill the
    rest of MATCH_FIELDS. Rows are deduplicated on (company, job_id or role)
    so re-running a search never creates duplicate lines.
    """
    today = date.today().isoformat()
    now = time.strftime("%Y-%m-%d %H:%M")
    csv_path.parent.mkdir(exist_ok=True)
    existing = set()
    if csv_path.exists():
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing.add((row["company"].lower(), row["job_id"] or row["role"].lower()))
    added = 0
    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MATCH_FIELDS)
        if not existing:
            writer.writeheader()
        for m in matches:
            key = (m["company"].lower(), m.get("job_id") or m["role"].lower())
            if key in existing:
                continue
            existing.add(key)
            writer.writerow({k: m.get(k, "") for k in MATCH_FIELDS} |
                            {"search_date": today, "searched_at": now})
            added += 1
    print(f"[matches] {csv_path.name}: +{added} new rows ({today})")
    return csv_path


if __name__ == "__main__":
    # Example: 24h-filtered search URL
    print(build_search_url("Machine Learning Engineer", geo="UK",
                           experience_levels=["2", "3"], posted_within="24h"))
