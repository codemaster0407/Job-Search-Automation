"""
Programmatic CV creation tool — reuses the manual pipeline in main.py by
IMPORTING it (main.py itself is never modified and still works unchanged
via `python main.py`).

Public API:
    create_cv_for_job(job_description, country='UK', genai_mode='auto',
                      dry_run=False) -> CVRunResult

CVRunResult: .job_dir (folder with CV.docx/pdf, Cover Letter.docx/pdf,
job_metadata.json), .ats_report summary, .metadata dict.

Differences from the manual flow:
- The job description is passed in-memory; master_data/job_description.txt
  is never touched, so manual runs are unaffected.
- Returns the created folder path so the tracker app can link the user
  straight to the generated CV.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import Config
from utils.cv_save import save_cv

# Import the manual pipeline as a library (module-level code in main.py is
# import-safe: everything happens inside its main() function)
import main as cv_pipeline


@dataclass
class CVRunResult:
    company: str
    role: str
    job_dir: Optional[str] = None      # None on dry_run or failure
    cv_file: Optional[str] = None
    ok: bool = False
    error: Optional[str] = None
    ats_report: str = ""
    metadata: dict = field(default_factory=dict)


def create_cv_for_job(job_description: str, country: str = "UK",
                      genai_mode: str = "auto", dry_run: bool = False) -> CVRunResult:
    """Run the full CV pipeline for one JD and return where the documents
    were written. Raises nothing on LLM/schema issues -- captured in .error."""
    result = CVRunResult(company="", role="")
    try:
        with open(Config.MASTER_CV_PATH, "r", encoding="utf-8") as f:
            master_cv_content = f.read()

        counts, is_genai = cv_pipeline.get_section_counts(job_description, genai_mode)
        prompt = cv_pipeline.create_prompt(job_description, master_cv_content,
                                           country, counts, is_genai)

        llm_json_output = None
        for attempt in range(1, cv_pipeline.GENERATION_ATTEMPTS + 1):
            print(f"[cv_tool] generation attempt {attempt}")
            output = cv_pipeline.gemini_free.gemini_call(
                prompt=prompt, response_schema=cv_pipeline.CVOutput)
            match = re.search(r"```(?:json)?\s*([\s\S]*?)```", output)
            json_str = match.group(1).strip() if match else output.strip()
            candidate = json.loads(json_str)
            wrong_counts = [k for k, n in counts.items()
                            if len(candidate.get(k, [])) != n]
            if not wrong_counts:
                llm_json_output = candidate
                break
            print(f"[cv_tool] wrong bullet counts in {wrong_counts}")
        if llm_json_output is None:
            result.error = "Bullet counts wrong after all generation attempts"
            return result

        llm_json_output = cv_pipeline.refine_output(
            llm_json_output, job_description, master_cv_content, country, counts)
        llm_json_output = cv_pipeline.clean_output(llm_json_output, counts)

        # Capture the ATS report instead of only printing it
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cv_pipeline.print_ats_report(llm_json_output)
        result.ats_report = buf.getvalue()

        result.company = llm_json_output.get("company_name", "")
        result.role = llm_json_output.get("job_title", "")
        result.metadata = llm_json_output

        if dry_run:
            result.ok = True
            return result

        cv_file = save_cv(llm_json_output, country=country)
        result.cv_file = cv_file
        result.job_dir = str(Path(cv_file).parent)
        result.ok = True
        print(f"[cv_tool] CV folder: {result.job_dir}")
        return result
    except Exception as e:
        result.error = f"{type(e).__name__}: {e}"
        print(f"[cv_tool] FAILED: {result.error}")
        return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Create a CV from a JD file "
                                     "(same pipeline as main.py, programmatic)")
    parser.add_argument("--jd-file", required=True, help="Path to a file containing the JD")
    parser.add_argument("--country", default="UK", choices=["UK", "IND"])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    jd = Path(args.jd_file).read_text(encoding="utf-8")
    res = create_cv_for_job(jd, country=args.country, dry_run=args.dry_run)
    print(json.dumps({"ok": res.ok, "job_dir": res.job_dir,
                      "error": res.error, "ats": res.ats_report}, indent=2))
