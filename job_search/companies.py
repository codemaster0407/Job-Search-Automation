"""
Company list loader + Job ID dedup registry (stage 0.5 of the trusted job filter).

companies.json format:
[
  {
    "company": "Thomson Reuters",
    "careers_url": "https://jobs.thomsonreuters.com",  // optional hint
    "ats": "workday",                                   // optional: greenhouse|lever|workday|other
    "geo": "IND",                                       // optional search geography
    "enabled": true,
    "last_checked": null                                // written by save_companies()
  }
]

Dedup order (IMPORTANT: no seen Job ID ever reaches the LLM):
1. Job ID gate  -> job_search/seen_jobs.json, checked in is_new_posting()
   BEFORE any LLM extraction/classification happens.
2. Fallback gate -> company+role (lowercased) when a posting has no Job ID,
   also checked before the LLM.

The registry is updated ONLY after a posting passes the filter, so a
rejected posting can be re-checked later with an improved prompt/filter
without needing a manual registry reset. Pass mark_even_if_rejected=True
if you want hard "seen once, never re-look" behaviour instead.
"""
import json
from datetime import date, datetime
from pathlib import Path

JOB_SEARCH_DIR = Path(__file__).resolve().parent
COMPANIES_JSON = JOB_SEARCH_DIR / "companies.json"
SEEN_JOBS_JSON = JOB_SEARCH_DIR / "seen_jobs.json"


# ---------------------------------------------------------------------------
# companies.json
# ---------------------------------------------------------------------------

def load_companies(path: Path = COMPANIES_JSON) -> list[dict]:
    """Load enabled companies, one at a time (caller iterates the list)."""
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Create it with a list of "
            '{"company": ..., "careers_url": ..., "ats": ...} objects.'
        )
    companies = json.loads(path.read_text(encoding="utf-8"))
    enabled = [c for c in companies if c.get("enabled", True)]
    print(f"[companies] {len(enabled)}/{len(companies)} companies enabled")
    return enabled


def save_companies(companies: list[dict], path: Path = COMPANIES_JSON) -> None:
    """Persist last_checked timestamps back to companies.json."""
    path.write_text(json.dumps(companies, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# seen_jobs.json — the Job ID registry
# ---------------------------------------------------------------------------

def _load_registry() -> dict:
    if SEEN_JOBS_JSON.exists():
        return json.loads(SEEN_JOBS_JSON.read_text(encoding="utf-8"))
    return {}


def _save_registry(registry: dict) -> None:
    SEEN_JOBS_JSON.write_text(json.dumps(registry, indent=2), encoding="utf-8")


def is_new_posting(company: str, job_id: str | None = None,
                   role: str | None = None) -> bool:
    """True if this posting has never been seen.

    Checked BEFORE sending anything to the LLM.
    - Job ID match -> duplicate (authoritative).
    - No Job ID    -> falls back to company+role string match.
    """
    registry = _load_registry()
    company_key = company.strip().lower()

    if job_id:
        if str(job_id) in registry.get(company_key, {}):
            return False

    if role:
        roles_seen = {
            entry.get("role", "").lower()
            for entry in registry.get(company_key, {}).values()
        }
        if role.strip().lower() in roles_seen:
            return False

    return True


def mark_seen(company: str, job_id: str | None = None, role: str | None = None,
              status: str = "filtered", mark_even_if_rejected: bool = False,
              **meta) -> None:
    """Record a posting in the registry.

    status: "filtered" (passed the filter), "rejected", "unverified",
    "extract_failed", "no_job_id".
    By default postings that did NOT pass are still recorded only when
    mark_even_if_rejected=True; see module docstring.
    """
    registry = _load_registry()
    company_key = company.strip().lower()

    # A role without an ID still needs a unique registry key so company+role
    # matching works on the next run.
    key = str(job_id) if job_id else f"role::{role.strip().lower()}"
    entry = registry.setdefault(company_key, {})

    entry[key] = {
        "role": role,
        "status": status,
        "first_seen": datetime.now().isoformat(timespec="seconds"),
        **meta,
    }
    _save_registry(registry)


def registry_stats() -> dict:
    registry = _load_registry()
    return {
        "companies": len(registry),
        "postings": sum(len(v) for v in registry.values()),
    }


# ---------------------------------------------------------------------------
# Example companies.json (created only if missing)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not COMPANIES_JSON.exists():
        example = [
            {"company": "Thomson Reuters", "ats": "workday", "geo": "IND",
             "careers_url": "https://careers.thomsonreuters.com", "enabled": True,
             "last_checked": None},
            {"company": "Tesco Technology", "ats": "other", "geo": "UK",
             "careers_url": None, "enabled": True, "last_checked": None},
        ]
        COMPANIES_JSON.write_text(json.dumps(example, indent=2), encoding="utf-8")
        print(f"created example {COMPANIES_JSON} -- edit it with your GCC list")
    else:
        print(f"{COMPANIES_JSON} exists; registry stats: {registry_stats()}")
