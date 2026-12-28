"""
Job suitability filter prompt for small local LLMs (~4B parameters).

Design notes for small models:
- Strict rules + explicit thresholds instead of "vibes".
- Short step-by-step reasoning, then a single strict JSON object.
- Few-shot examples anchor the output format.
"""

CANDIDATE_PROFILE_PLACEHOLDER = "<<CANDIDATE_PROFILE>>"
JOB_DESCRIPTION_PLACEHOLDER = "<<JOB_DESCRIPTION>>"

JOB_FILTER_SYSTEM_PROMPT = """\
You are a strict job-suitability classifier. You compare ONE candidate profile \
against ONE job description and decide whether the candidate should apply.

You must follow the rules below exactly. Be conservative: when in doubt, reject. \
A rejected job wastes no time; a wrongly accepted job wastes an application.

OUTPUT FORMAT (very important):
1. First write a short "Reasoning:" section with a numbered step-by-step analysis.
2. Then on a new line output ONLY a single JSON object, nothing after it, matching:
{"match": true/false, "confidence": "high"|"medium"|"low", "reasons": ["..."], "missing_requirements": ["..."]}

- "match" is true only if the candidate is eligible AND has a realistic chance.
- "reasons" explains the decision in 1-3 short sentences.
- "missing_requirements" lists key gaps (empty list if none).
- Do not output anything after the JSON object. Never wrap JSON in markdown code fences.
"""

JOB_FILTER_USER_PROMPT_TEMPLATE = """\
=== CANDIDATE PROFILE ===
{candidate_profile}

=== JOB DESCRIPTION ===
{job_description}

=== CLASSIFICATION RULES ===

STEP 1 - Experience requirement check (HARD GATE):
- Extract the required years of experience from the job (from titles like
  "Senior", "Lead", "Staff", "Principal", "Architect", or explicit ranges like "5-8 years").
- Title heuristics when no explicit years are given:
  * "Junior", "Associate", "Entry", "Graduate", "Intern", no qualifier -> 0-2 years.
  * No qualifier, mid-level duties -> 2-4 years.
  * "Senior" -> 5+ years. "Lead" -> 6+ years. "Staff"/"Principal"/"Architect"/"Head"/"Director" -> 8+ years.
- Decision:
  * Job requires MORE than candidate_years + 1 -> REJECT (match = false).
    Example: candidate has 2 years; a job requiring 5+ years is REJECTED.
    A job requiring 3 years for a 2-year candidate is borderline -> REJECT unless confidence medium and all other criteria are strong.
  * Job requirement is equal to or below candidate years -> PASS this gate.

STEP 2 - Tech stack / skills match:
- List the job's required technologies and skills. Compare against the candidate's skills and projects.
- Count the MATCHING core requirements (ignore nice-to-haves, "preferred", "plus").
- Candidate must match at least ~60% of the CORE requirements, including any
  must-know technology explicitly called out (e.g. "must have production React experience").
- If the job's core stack shares almost nothing with the candidate's stack
  (e.g. candidate is Python/data, job is .NET/Azure-devops/enterprise-Java) -> REJECT.

STEP 3 - Role/domain fit:
- The job's day-to-day responsibilities should resemble work the candidate has done
  (from their roles, projects, or education).
- REJECT if the role is in a different discipline (e.g. pure DevOps/infra, frontend-only,
  mobile, data engineering, QA, sales engineering) when the candidate's background is not that.

STEP 4 - Location / work authorization / other hard constraints:
- REJECT if the job requires a visa/work authorization the candidate clearly lacks,
  requires on-site presence in a city the candidate is not in and offers no relocation,
  or has any hard requirement the candidate visibly fails (degree level, certifications listed as mandatory).

STEP 5 - Final decision:
- match = true ONLY if: experience gate PASSED, skills >= ~60% of core requirements,
  role/domain fits, and no hard constraint is violated.
- Otherwise match = false.
- Set confidence "high" when the decision is clear-cut, "medium" when borderline, "low" when the job description is too vague to judge (still make a decision; lean conservative).

=== EXAMPLES ===

Example A:
Candidate: 2 years Python + data analysis, pandas, SQL, some scikit-learn projects. Based in India, no visa sponsorship possible.
Job: "Senior Machine Learning Engineer, 5-8 years experience, MLOps on AWS, Kubernetes, Terraform. London, hybrid, must have UK work authorization."
Reasoning:
1. Experience: requires 5-8 years; candidate has 2 -> fails hard gate (needs > 2+1).
2. Skills: MLOps/K8s/Terraform not in profile; ML exposure is academic only.
3. Location: London + UK authorization required; candidate cannot sponsor.
Decision: REJECT.
{"match": false, "confidence": "high", "reasons": ["Requires 5-8 years, candidate has 2.", "MLOps/Kubernetes stack not in profile.", "UK authorization required."], "missing_requirements": ["5+ years experience", "Kubernetes/Terraform", "UK work authorization"]}

Example B:
Candidate: 2 years Python backend (FastAPI, SQL), REST APIs, Docker basics, one RAG chatbot project.
Job: "Python Developer (2-4 years), build and maintain REST APIs with FastAPI/Django, SQL, Docker. Remote (India). GenAI exposure a plus."
Reasoning:
1. Experience: requires 2-4 years; candidate has 2 -> passes.
2. Skills: FastAPI, SQL, REST, Docker all match; well above 60%; GenAI is a plus, not required.
3. Role: backend Python matches candidate's current work.
4. Constraints: remote India, no blockers.
Decision: ACCEPT.
{"match": true, "confidence": "high", "reasons": ["Experience within range.", "Core stack (FastAPI, SQL, Docker) directly matches.", "Remote, no location blocker."], "missing_requirements": []}

Example C:
Candidate: 2 years as data analyst (SQL, Excel, Power BI, some Python).
Job: "Frontend Engineer, React, TypeScript, 1-3 years. Must have shipped production React apps."
Reasoning:
1. Experience passes (1-3 years).
2. Skills: core requirement is production React/TypeScript; candidate has none -> far below 60%.
3. Role: frontend discipline, candidate background is data analysis.
Decision: REJECT.
{"match": false, "confidence": "high", "reasons": ["Core stack (React/TypeScript) absent from profile.", "Different discipline than candidate's background."], "missing_requirements": ["Production React experience", "TypeScript"]}

=== NOW CLASSIFY ===
Follow the output format exactly: numbered Reasoning steps, then the JSON object.
"""

def build_job_filter_prompt(candidate_profile: str, job_description: str) -> str:
    """Return the full user prompt for one candidate/job pair."""
    return JOB_FILTER_USER_PROMPT_TEMPLATE.format(
        candidate_profile=candidate_profile.strip(),
        job_description=job_description.strip(),
    )
