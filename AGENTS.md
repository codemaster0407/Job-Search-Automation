# AGENTS.md

Two parts:

1. **CV pipeline** (`main.py`) — generates a tailored CV and cover letter (.docx + .pdf) for one job. It reads a master CV and a job description, asks Gemini for structured JSON, fact-checks the JSON in a second LLM call, and then renders the documents.
2. **Job tracker / trusted job filter** (`tracker/` + `job_search/`) — a local web app plus a BrowserOS neo agent workflow that finds LinkedIn postings, dedups them against a seen-jobs registry, filters them with a local LLM, and lets you generate CVs from the dashboard.

The CV pipeline is the engine; the tracker drives it. `main.py` is never modified by the tracker code — the tracker imports it as a library via `job_search/resume_creation_tool.py`.

## Running it

Always use the `job-search` conda env. The default `python` does not have `google-genai` installed.

```bash
/Applications/anaconda3/envs/job-search/bin/python main.py --country UK --dry-run   # preview only
/Applications/anaconda3/envs/job-search/bin/python main.py --country UK             # generate + save
```

| Argument | Values | Meaning |
|---|---|---|
| `--country` | `UK` \| `IND` (required) | Picks the spelling (UK/Indian English) and the CV template: `UK` → `utils/doc_create.py`, `IND` → `utils/doc_create_ind.py` (the IND template also includes the Techolution internship section) |
| `--dry-run` | flag | Prints the ATS coverage report and the generated JSON. Saves nothing and does not log to the tracker |
| `--genai` | `auto` (default) \| `on` \| `off` | `auto` uses 6 Awone AI bullets instead of 4 when the JD contains ≥3 GenAI/agentic terms. `on`/`off` force it |

Do a `--dry-run` first. Only do a real run once the output looks right.

**Programmatic use** (how the tracker calls it): `job_search/resume_creation_tool.py` exposes `create_cv_for_job(job_description, country='UK', genai_mode='auto', dry_run=False) -> CVRunResult`. It passes the JD in-memory — `master_data/job_description.txt` is never touched, so manual runs are unaffected. `CVRunResult` gives `.job_dir`, `.cv_file`, `.ats_report` and `.metadata`.

## Inputs — which files to edit

| File | What goes in it |
|---|---|
| `master_data/job_description.txt` | **Replace its whole contents with the target job description before each run** |
| `master_data/master_cv_context.md` | The candidate's full background, which is the only source of truth for CV content. Each role header is tagged `[ROLE: <json_key>]` (e.g. `awone_data_science_intern_points`). Generated bullets for a key come only from that role, so keep the tags when editing |
| `Config.py` | Paths to the two files above |

## Finding jobs (automated: tracker + BrowserOS neo)

LinkedIn requires sign-in and blocks plain scraping, so searching runs through **BrowserOS neo** (the agent browser with live logins), driven from the OpenCode session. The Node tracker (`tracker/server.js`, port 5001) holds the search queue and the job store; the agent is the consumer of the queue and the producer of results.

Agent API (the agent calls these, the UI sets up the requests):

- `GET  /api/agent/queue` → queued search requests
- `POST /api/agent/search-start` → mark a request as running
- `POST /api/agent/results` → `{requestId, jobs:[{company, role, jobId, url, location, description, source}]}` (deduped on import)
- `POST /api/agent/search-done` → `{requestId, status, note}`
- Also: `GET /api/jobs`, `POST /api/search`, `GET/POST /api/companies`, `GET /api/profile`, `POST /api/jobs/:id/cv` (runs the CV pipeline), `POST /api/jobs/:id/reveal`

Workflow per search run:
1. Pick up a request from the queue (or the user adds one in the UI). Build the LinkedIn search URL with `job_search.linkedin_search.build_search_url()` (keywords, geoId, `f_TPR` age filter codes in `TIME_FILTERS`) and open it in a BrowserOS neo tab.
2. Walk the listing; open each posting and expand "See more" to get the full description text.
3. Skip postings whose company+role already exists in `job_applications.csv` or a `jobs_csv/<Company>/` folder (including dated copies like `<Company>_2026-01-02`) — see `already_applied()`. Also skip roles clearly out of reach (e.g. Senior/Staff asking 5+ years).
4. Submit the postings back via `POST /api/agent/results`, then `POST /api/agent/search-done`.
5. The tracker stores jobs in `tracker/data/jobs.json` with status `new` → the dashboard shows them; **Create CV** on a job runs `create_cv_for_job` in the background and fills `cvDir` when done.
6. Never click Apply / Easy Apply or submit anything on LinkedIn. The user reviews the generated CV and applies themselves.

### Trusted job filter (`job_search/`)

Deterministic Python + local LLM — no LLM sees a job that dedup already rejected:

| Stage | File | What it does |
|---|---|---|
| 0 | `linkedin_search.py` | Build search URLs, save postings to `job_search/search_results/<query_id>.json`, append filter-passing jobs to `job_matches.csv` |
| 0.5 | `companies.py` | `companies.json` registry + Job ID dedup (`seen_jobs.json`, checked in `is_new_posting()` **before** any LLM; fallback gate = lowercased company+role). The registry is updated only after a posting *passes* the filter, so rejected jobs can be re-checked later with a better filter |
| 1 | `extraction.py` | LLM extracts `JobFields` (experience years, role, tech requirements, location) via Guardrails AI `for_pydantic`, then ProvenanceNLI verifies each field is entailed by the JD text (local NLI, fail closed). Needs `guardrails-ai guardrails-ai-provenance-nli sentence-transformers` (install with `--full`) |
| 2 | `prompt.py` | Strict suitability prompt for a small local LLM (~4B): numbered reasoning then one strict JSON `{match, confidence, reasons, missing_requirements}`. Conservative by design — when in doubt, reject |

The local LLM is `RedHatAI/Phi-4-mini-instruct-FP8-dynamic` served with `vllm-mlx` on `127.0.0.1:8000`.

### Legacy fallback (manual LinkedIn search)

If the tracker stack isn't running, the old manual flow still works: open `https://www.linkedin.com/jobs/search-results/?...keywords=Machine%20Learning%20Engineer...` in the user's logged-in browser, go through the postings, and for each chosen job write the full description into `master_data/job_description.txt` and run `main.py --dry-run` → real run, **one at a time** (the input file is overwritten on every run). Set `--country` from the job's location (`UK` / `IND`).

## Outputs

A real (non-dry) run writes to `jobs_csv/<Company_Name>/`:
- `Chaitanya Srikanth CV.docx/.pdf`
- `Chaitanya Srikanth - Cover Letter.docx/.pdf`
- `job_metadata.json` (the full LLM output)

It also adds a row to `job_applications.csv` (the application tracker; duplicate company+role pairs are skipped). Running again for the same company never overwrites: the new output goes to `jobs_csv/<Company>_<YYYY-MM-DD>/` (with `_v2`, `_v3`, … for more runs on the same day).

## Requirements

- `.env` in the repo root:
  - `GEMINI_API_KEY` (required)
  - `GEMINI_MODEL` (optional, default `gemini-3.5-flash`)
  - `Z_AI` (GLM fallback key, used only when every Gemini model returns 429/503)
  - `GLM_MODEL` (optional)
- LibreOffice `soffice` on PATH, used for the .docx → .pdf conversion in `utils/docx_2_pdf.py`
- Python deps are in `requirements.txt`
- Tracker stack extras: `uv` (creates the isolated `.venv-tracker`), `vllm-mlx` (`uv tool install vllm-mlx`) for the local filter LLM. Guardrails/NLI packages are optional (`--full` install) — without them the extraction stage falls back to plain LLM JSON

## Pipeline (main.py)

1. `get_section_counts` sets the bullets per section (`SECTION_COUNTS`, with GenAI override).
2. `create_prompt` builds the generation prompt → `gemini_free.gemini_call` with the `CVOutput` schema (retried up to `GENERATION_ATTEMPTS` if the bullet counts are wrong).
3. `refine_output` runs the fact-check pass (`RefinedSections` schema). It only accepts a refined section if its shape is still valid.
4. `clean_output` → `print_ats_report` → `utils/cv_save.save_cv`.

The model fallback order lives in `llm_call/gemini_free.py`: primary model ×2 → `gemini-2.5-flash-lite` → GLM.

## Tracker web apps

Two implementations exist; the **Node tracker is the current one** (it holds the live job store the BrowserOS agent writes to):

| App | Run | Port | Notes |
|---|---|---|---|
| `tracker/server.js` (Node/Express, current) | `cd tracker && node server.js` (`npm install` once) | 5001 | UI in `tracker/public/index.html`; data in `tracker/data/*.json` (`jobs.json`, `profile.json`, `search-requests.json`). Serves the agent API above; CV generation shells out to the Python pipeline with `PYTHON_BIN` (default: the `job-search` conda env) |
| `tracker_app.py` (Flask, earlier iteration) | `scripts/start_tracker.sh` (also starts the vllm-mlx server) | 5001 | Screens: Companies (add name + optional careers URL), Dashboard (jobs from `job_matches.csv` + `job_search/search_results/*.json`), Create CV via background threads. Search execution is NOT part of this app — the agent runs from the OpenCode session and the app picks up its output files |

**Port conflict:** both default to 5001 — run only one at a time (or set `PORT`).

`scripts/start_tracker.sh` does the full stack in one go: creates/reuses the uv venv `.venv-tracker`, installs deps (add `--full` for guardrails + NLI + embeddings), starts `vllm-mlx serve RedHatAI/Phi-4-mini-instruct-FP8-dynamic` on port 8000 (skipped if already healthy), then launches the Flask UI in the foreground (Ctrl+C stops everything). Logs go to `logs/`.

## Rules when changing things

- Never let generated content claim anything that is absent from the master CV. JD skills the candidate lacks belong in `gaps`, never in bullets or skills.
- If you add or rename a CV section, update `SECTION_COUNTS`, `CVOutput`, `RefinedSections` and both templates in `utils/doc_create*.py`.
- Treat any `[CHECK]` lines in the run output as claims a human must verify before sending.
- Don't commit `.env`, `jobs_csv/` or `*.csv` (they are already in `.gitignore`).
- Keep `main.py` import-safe: everything must stay inside `main()` because the tracker imports it as a library.
- `main.py` and the master-CV rules are the single source of truth — the tracker (`tracker/server.js`, `tracker_app.py`) must only call the pipeline, never reimplement or duplicate CV logic.
- Don't weaken the filter gates: the Job ID dedup in `companies.is_new_posting()` runs **before** any LLM, and `extraction.py` fails closed on unverified fields. The seen-jobs registry only updates after a job *passes*.
- Never auto-apply anywhere in the pipeline or the tracker apps — the user always applies manually.
- `tracker/data/*.json`, `logs/` and `.venv-tracker/` are runtime state (add to `.gitignore` before committing them).
