"""
Tracker application — local web UI for the trusted job filter pipeline.

Run:
    /Applications/anaconda3/envs/job-search/bin/pip install flask
    /Applications/anaconda3/envs/job-search/bin/python tracker_app.py
    -> open http://127.0.0.1:5001

Screens / actions:
1. Companies  (GET /companies, POST /companies/add)
   Add a company by NAME only, or name + career page URL. With a URL the
   browser agent has a starting point; name-only companies are searched by
   BrowserOS neo (the LLM picks the query).
2. Dashboard  (GET /)
   Shows new jobs from job_matches.csv (the filter's output) + everything in
   job_search/search_results/*.json. Each job: role, company, location,
   search date, Apply link, and a Create CV button.
3. Create CV  (POST /create_cv)
   Runs job_search.resume_creation_tool.create_cv_for_job in a background
   thread; the dashboard shows the job's folder (jobs_csv/<Company>/...) with
   the generated CV + cover letter as soon as it is done. The manual pipeline
   (python main.py) is untouched and can run in parallel.

Search execution itself is NOT part of the web app: the agent runs from the
OpenCode session (BrowserOS neo). The app picks up its output files. The
POST /api/note-search-run endpoint just records that a run happened.
"""
import csv
import json
import threading
import time
from datetime import date
from pathlib import Path

from flask import Flask, jsonify, redirect, request, url_for

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

from job_search.companies import (COMPANIES_JSON, load_companies,   # noqa: E402
                                  registry_stats, save_companies)
from job_search.linkedin_search import (MATCHES_CSV, RESULTS_DIR,   # noqa: E402
                                        load_postings)

APP_DIR = Path(__file__).resolve().parent
CV_TASKS_JSON = APP_DIR / "cv_tasks.json"

app = Flask(__name__)

# ---------------------------------------------------------------------------
# CV task runner (background threads)
# ---------------------------------------------------------------------------

_tasks_lock = threading.Lock()


def _load_tasks() -> dict:
    if CV_TASKS_JSON.exists():
        return json.loads(CV_TASKS_JSON.read_text(encoding="utf-8"))
    return {}


def _save_tasks(tasks: dict) -> None:
    CV_TASKS_JSON.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def _task_key(company: str, job_id: str, role: str) -> str:
    return f"{company.lower()}|{job_id or role.lower()}"


def _run_cv_task(key: str, job_description: str, country: str, meta: dict):
    from job_search.resume_creation_tool import create_cv_for_job
    with _tasks_lock:
        tasks = _load_tasks()
        tasks[key] = {"status": "running", "company": meta.get("company", ""),
                      "role": meta.get("role", ""), "country": country}
        _save_tasks(tasks)
    res = create_cv_for_job(job_description, country=country)
    with _tasks_lock:
        tasks = _load_tasks()
        tasks[key] = {
            "status": "done" if res.ok else "failed",
            "company": res.company or meta.get("company", ""),
            "role": res.role or meta.get("role", ""),
            "job_dir": res.job_dir,
            "error": res.error,
            "ats_report": res.ats_report[-2000:],
            "finished_at": time.strftime("%Y-%m-%d %H:%M"),
        }
        _save_tasks(tasks)


def start_cv_task(company: str, role: str, job_id: str, url: str,
                  job_description: str, country: str) -> dict:
    """Start CV generation in the background. Returns the task state."""
    key = _task_key(company, job_id, role)
    with _tasks_lock:
        tasks = _load_tasks()
        if tasks.get(key, {}).get("status") == "running":
            return {"key": key, **tasks[key], "already_running": True}
        tasks[key] = {"status": "queued", "company": company, "role": role}
        _save_tasks(tasks)
    meta = {"company": company, "role": role}
    threading.Thread(target=_run_cv_task, args=(key, job_description, country, meta),
                     daemon=True).start()
    return {"key": key, "status": "queued"}


# ---------------------------------------------------------------------------
# Job feed: job_matches.csv + search_results/*.json
# ---------------------------------------------------------------------------

def _read_matches() -> list[dict]:
    if not MATCHES_CSV.exists():
        return []
    with open(MATCHES_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_search_results() -> list[dict]:
    postings = []
    if RESULTS_DIR.exists():
        for path in RESULTS_DIR.glob("*.json"):
            for p in load_postings(path.stem):
                p.setdefault("source", path.stem)
                postings.append(p)
    return postings


def collect_jobs() -> list[dict]:
    """Merged, newest-first job list for the dashboard."""
    tasks = _load_tasks()
    jobs, seen_keys = [], set()

    def add(job: dict, status: str):
        key = _task_key(job.get("company", ""), job.get("job_id", ""), job.get("role", ""))
        if key in seen_keys:
            return
        seen_keys.add(key)
        job["task_key"] = key
        job["cv_status"] = tasks.get(key, {}).get("status", "")
        job["cv_dir"] = tasks.get(key, {}).get("job_dir", "")
        job["cv_error"] = tasks.get(key, {}).get("error", "")
        if not job.get("status"):
            job["status"] = status
        jobs.append(job)

    for m in _read_matches():          # filter output = trusted shortlist
        add({"company": m.get("company", ""), "role": m.get("role", ""),
             "location": m.get("location", ""), "job_id": m.get("job_id", ""),
             "url": m.get("url", ""), "search_date": m.get("search_date", ""),
             "confidence": m.get("match_confidence", ""),
             "source": m.get("source", "")}, "filtered")
    for p in _read_search_results():   # raw scraped postings
        add({"company": p.get("company", ""), "role": p.get("role", ""),
             "location": p.get("location", ""), "job_id": p.get("job_id", ""),
             "url": p.get("url", ""), "search_date": p.get("scraped_at", ""),
             "description": p.get("description", ""),
             "source": p.get("source", "")}, "new")
    return jobs


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def dashboard():
    return DASHBOARD_HTML.replace("__JOBS_JSON__", json.dumps(collect_jobs()))


@app.route("/companies", methods=["GET"])
def companies_page():
    companies = []
    if COMPANIES_JSON.exists():
        companies = json.loads(COMPANIES_JSON.read_text(encoding="utf-8"))
    return COMPANIES_HTML.replace("__COMPANIES_JSON__", json.dumps(companies))


@app.route("/companies/add", methods=["POST"])
def companies_add():
    data = json.loads(COMPANIES_JSON.read_text(encoding="utf-8")) if COMPANIES_JSON.exists() else []
    payload = request.form if request.form else (request.get_json(silent=True) or {})
    name = (payload.get("company") or "").strip()
    careers_url = (payload.get("careers_url") or "").strip()
    geo = (payload.get("geo") or "UK").strip().upper()
    if not name:
        return {"error": "company name required"}, 400
    if any(c["company"].lower() == name.lower() for c in data):
        return {"error": f"{name} already in list"}, 409
    data.append({
        "company": name,
        "careers_url": careers_url or None,   # name-only -> agent picks the search query
        "ats": None,
        "geo": geo,
        "enabled": True,
        "last_checked": None,
    })
    save_companies(data)
    return redirect(url_for("companies_page")) if request.form else ({"ok": True}, 200)


@app.route("/companies/<path:name>/toggle", methods=["POST"])
def companies_toggle(name):
    companies = json.loads(COMPANIES_JSON.read_text(encoding="utf-8"))
    for c in companies:
        if c["company"].lower() == name.lower():
            c["enabled"] = not c.get("enabled", True)
    save_companies(companies)
    return redirect(url_for("companies_page"))


@app.route("/create_cv", methods=["POST"])
def create_cv():
    data = request.get_json(force=True)
    company = data.get("company", "")
    role = data.get("role", "")
    jd = data.get("description", "")
    country = data.get("country", "UK")
    if not jd:
        return {"error": "no job description stored for this posting — "
                         "open it via Apply link, or re-scrape with the agent"}, 400
    res = start_cv_task(company, role, data.get("job_id", ""), data.get("url", ""),
                        jd, country)
    return res


@app.route("/api/tasks")
def api_tasks():
    return jsonify(_load_tasks())


@app.route("/api/stats")
def api_stats():
    return jsonify({**registry_stats(),
                    "jobs": len(collect_jobs()),
                    "date": date.today().isoformat()})


# ---------------------------------------------------------------------------
# Inline UI (single file, no static assets)
# ---------------------------------------------------------------------------

_BASE = """<!doctype html><html><head><meta charset="utf-8">
<title>Job Tracker</title><style>
body{font-family:-apple-system,sans-serif;margin:2rem;max-width:60rem;background:#fafafa;color:#222}
h1{font-size:1.4rem} .card{background:#fff;border:1px solid #ddd;border-radius:8px;padding:1rem;margin:.6rem 0}
.meta{color:#666;font-size:.85rem} button,.btn{padding:.4rem .8rem;border-radius:6px;border:1px solid #888;
background:#eee;cursor:pointer;text-decoration:none;color:#222;font-size:.9rem}
button:disabled{opacity:.5;cursor:default} .tag{font-size:.75rem;padding:.15rem .5rem;border-radius:99px;background:#e2e8f0}
.filtered .tag{background:#dcfce7}.done .tag{background:#dbeafe}.failed .tag{background:#fee2e2}
input,select{padding:.4rem;border:1px solid #bbb;border-radius:6px;width:100%%;box-sizing:border-box}
form.add{display:grid;grid-template-columns:1fr 1fr 100px auto;gap:.5rem;align-items:center}
.dir{font-family:monospace;font-size:.8rem;background:#f1f5f9;padding:.2rem .4rem;border-radius:4px}
</style></head><body>"""

DASHBOARD_HTML = _BASE + """
<h1>Job Tracker — new jobs <span class="tag" id="count"></span></h1>
<p><a class="btn" href="/companies">Manage companies</a> <span class="meta">agent runs from the CLI; this page shows its results</span></p>
<div id="jobs"></div>
<script>
const jobs = __JOBS_JSON__;
document.getElementById('count').textContent = jobs.length + ' jobs';
const el = document.getElementById('jobs');
if (!jobs.length) el.innerHTML = '<p class="meta">No jobs yet — run the search agent first.</p>';
jobs.forEach(j => {
  const cls = j.cv_status === 'done' ? 'done' : j.cv_status === 'failed' ? 'failed' : (j.status === 'filtered' ? 'filtered' : '');
  const d = document.createElement('div');
  d.className = 'card ' + cls;
  d.innerHTML = `
    <b>${j.role}</b> — ${j.company} <span class="tag">${j.status}${j.cv_status ? ' · cv: ' + j.cv_status : ''}</span>
    <div class="meta">${j.location || ''} · ${j.search_date || ''} · ${j.source || ''} ${j.confidence ? '· confidence: ' + j.confidence : ''}</div>
    ${j.url ? `<p><a href="${j.url}" target="_blank">Apply / view posting ↗</a></p>` : ''}
    ${j.cv_dir ? `<p>CV ready: <span class="dir">${j.cv_dir}</span></p>` : ''}
    ${j.cv_error ? `<p class="meta" style="color:#b00">CV error: ${j.cv_error}</p>` : ''}
    <div class="actions">
      <select class="country"><option value="UK">UK</option><option value="IND">IND</option></select>
      <button class="mkcv">Create CV</button>
    </div>`;
  d.querySelector('.mkcv').onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = 'Generating…';
    const r = await fetch('/create_cv', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({company:j.company, role:j.role, job_id:j.job_id, url:j.url,
                            description:j.description || '', country:d.querySelector('.country').value})});
    const out = await r.json();
    if (out.status === 'running' || out.status === 'queued') setTimeout(() => location.reload(), 3000);
    else if (out.error) { e.target.textContent = 'Failed'; d.querySelector('.actions').insertAdjacentHTML('afterend', `<p class="meta" style="color:#b00">${out.error}</p>`); }
    else location.reload();
  };
  el.appendChild(d);
});
</script></body></html>"""

COMPANIES_HTML = _BASE + """
<h1>Companies <span class="tag" id="count"></span></h1>
<p><a class="btn" href="/">← Back to jobs</a></p>
<form class="add" method="post" action="/companies/add">
  <input name="company" placeholder="Company / GCC name (required)" required>
  <input name="careers_url" placeholder="Career page URL (optional — agent searches if empty)">
  <input name="geo" placeholder="UK / IND" value="UK">
  <button>Add</button>
</form>
<div id="list"></div>
<script>
const companies = __COMPANIES_JSON__;
document.getElementById('count').textContent = companies.filter(c=>c.enabled).length + ' enabled / ' + companies.length;
const el = document.getElementById('list');
companies.forEach(c => {
  const d = document.createElement('div');
  d.className = 'card';
  d.innerHTML = `<b>${c.company}</b> <span class="tag">${c.enabled ? 'enabled' : 'disabled'}</span>
    <div class="meta">${c.careers_url ? 'career page: ' + c.careers_url : 'no career page — agent will search by name'} · geo: ${c.geo || '-'} · last checked: ${c.last_checked || 'never'}</div>
    <form method="post" action="/companies/${encodeURIComponent(c.company)}/toggle"><button>${c.enabled ? 'Disable' : 'Enable'}</button></form>`;
  el.appendChild(d);
});
</script></body></html>"""


if __name__ == "__main__":
    app.run(port=5001, debug=False)
