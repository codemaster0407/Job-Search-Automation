# AGENTS.md

Generates a tailored CV and cover letter (.docx + .pdf) for one job. It reads a master CV and a job description, asks Gemini for structured JSON, fact-checks the JSON in a second LLM call, and then renders the documents.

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

## Inputs — which files to edit

| File | What goes in it |
|---|---|
| `master_data/job_description.txt` | **Replace its whole contents with the target job description before each run** |
| `master_data/master_cv_context.md` | The candidate's full background, which is the only source of truth for CV content. Each role header is tagged `[ROLE: <json_key>]` (e.g. `awone_data_science_intern_points`). Generated bullets for a key come only from that role, so keep the tags when editing |
| `Config.py` | Paths to the two files above |

## Finding jobs (LinkedIn search)

Search source: Machine Learning Engineer roles on LinkedIn.

```
https://www.linkedin.com/jobs/search-results/?currentJobId=4377843079&showHowYouFit=HOW_YOU_FIT&keywords=Machine%20Learning%20Engineer&origin=QUALIFICATION_LANDING&originToLandingJobPostings=4377843079%2C4482137322%2C4483236916%2C4435514955&geoId=90009650
```

LinkedIn requires sign-in and blocks automated scraping. Open this link in the user's own logged-in browser (e.g. the Claude in Chrome tools). Don't use `requests`/Selenium or the scrapers in `job_search/`, because none of them support LinkedIn. To search for a different role, change the `keywords=` parameter.

Workflow:
1. Open the link and go through the job list. Open each posting and expand the full description ("See more").
2. Skip a posting if the company + role is already in `job_applications.csv` or has a folder under `jobs_csv/` (including dated copies like `<Company>_<YYYY-MM-DD>`). Also skip roles clearly out of reach (e.g. Senior/Staff positions asking 5+ years).
3. Show the user a shortlist (title, company, location, link) and let them choose which ones to generate for.
4. For each chosen job, **one at a time** (the input file is overwritten on every run):
   - Write the title, company, location and the full description text into `master_data/job_description.txt`.
   - Run with `--dry-run` and check the output.
   - Then do a real run. Set `--country` from the job's location (`UK` for UK roles, `IND` for India).
5. Never click Apply / Easy Apply or submit anything on LinkedIn. The user reviews the generated CV and applies themselves.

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

## Pipeline (main.py)

1. `get_section_counts` sets the bullets per section (`SECTION_COUNTS`, with GenAI override).
2. `create_prompt` builds the generation prompt → `gemini_free.gemini_call` with the `CVOutput` schema (retried up to `GENERATION_ATTEMPTS` if the bullet counts are wrong).
3. `refine_output` runs the fact-check pass (`RefinedSections` schema). It only accepts a refined section if its shape is still valid.
4. `clean_output` → `print_ats_report` → `utils/cv_save.save_cv`.

The model fallback order lives in `llm_call/gemini_free.py`: primary model ×2 → `gemini-2.5-flash-lite` → GLM.

## Rules when changing things

- Never let generated content claim anything that is absent from the master CV. JD skills the candidate lacks belong in `gaps`, never in bullets or skills.
- If you add or rename a CV section, update `SECTION_COUNTS`, `CVOutput`, `RefinedSections` and both templates in `utils/doc_create*.py`.
- Treat any `[CHECK]` lines in the run output as claims a human must verify before sending.
- Don't commit `.env`, `jobs_csv/` or `*.csv` (they are already in `.gitignore`).
