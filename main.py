from llm_call import gemini_free
import Config
import html
import json
import re
import argparse
from typing import List, Literal
from pydantic import BaseModel
from utils.cv_save import save_cv


# Number of bullets each CV section must have (the docx templates render these keys)
SECTION_COUNTS = {
    'awone_data_scientist_points': 4,
    'awone_data_science_intern_points': 4,
    'dissertation_project_points': 2,
    'techolution_associate_ai_engineer_points': 3,
    'achievements': 2,
}
GENERATION_ATTEMPTS = 2

# Awone AI has more GenAI/agentic material than fits in 4 bullets — use it when the JD asks for that
GENAI_RESEARCH_POINTS = 6
GENAI_TERMS = [
    r'generative ai', r'gen ?ai', r'llms?', r'large language models?', r'agentic', r'ai agents?',
    r'multi-agent', r'rag', r'retrieval[- ]augmented', r'langchain', r'langgraph', r'llamaindex',
    r'prompt engineering', r'fine-?tun\w*', r'rlhf', r'reinforcement learning', r'transformers?',
    r'vector (?:database|db|store)s?', r'embeddings?', r'tool (?:use|calling)', r'function calling',
    r'mcp', r'frontier models?', r'foundation models?', r'openai', r'gpt-?\w*', r'mistral', r'llama',
]
GENAI_MIN_TERMS = 5


def genai_terms_in(job_description):
    jd = job_description.lower()
    return [t for t in GENAI_TERMS if re.search(rf'\b{t}\b', jd)]


def get_section_counts(job_description, genai_mode='auto'):
    counts = dict(SECTION_COUNTS)
    hits = genai_terms_in(job_description)
    is_genai = genai_mode == 'on' or (genai_mode == 'auto' and len(hits) >= GENAI_MIN_TERMS)
    if is_genai:
        counts['awone_data_science_intern_points'] = GENAI_RESEARCH_POINTS
    print(f'GenAI/agentic role: {is_genai} (mode={genai_mode}, {len(hits)} JD terms matched)')
    return counts, is_genai


class RequirementMatch(BaseModel):
    requirement: str
    priority: Literal['must_have', 'nice_to_have', 'domain_keyword', 'soft_skill']
    jd_keywords: List[str]
    cv_evidence: str
    evidence_role: str
    has_evidence: bool


class CVOutput(BaseModel):
    jd_requirement_mapping: List[RequirementMatch]
    ats_keywords: List[str]
    gaps: List[str]
    professional_summary: str
    awone_data_scientist_points: List[str]
    awone_data_science_intern_points: List[str]
    dissertation_project_points: List[str]
    techolution_associate_ai_engineer_points: List[str]
    skills: List[str]
    databases: List[str]
    achievements: List[str]
    cover_letter: str
    job_title: str
    company_name: str
    job_seniority_level: Literal['Experienced', 'Graduate Scheme', 'Entry Level', 'Internship']


def create_prompt(job_description, master_cv_content, country, counts=SECTION_COUNTS, is_genai=False):

    language_map = {
        'IND': 'Indian English',
        'UK': 'UK English',
    }
    language = language_map.get(country, 'UK English')
    c = counts
    genai_note = (
        ' This JD is generative/agentic-AI focused: cover the Agentic RAG / LLM work (LangGraph agentic workflow, '
        'RAG retrieval gains, RL fine-tuning, agentic task automation) alongside any JD-relevant healthcare agentic work, '
        'one distinct project per bullet'
    ) if is_genai else ''

    main_prompt = f'''
You are a senior technical recruiter and ATS-optimisation specialist. You tailor a candidate's CV to ONE specific job so that (a) it scores as highly as possible in an Applicant Tracking System and (b) a hiring manager skimming it for 10 seconds sees the candidate's most relevant, job-specific experience first.

The single biggest failure mode to avoid: producing a generic CV that rewords the same "headline" bullets for every job. Your job is to SELECT the master-CV facts that best prove the candidate meets THIS job description, even when those facts are lower down or less "impressive" in the master CV.

<job_description>
{job_description}
</job_description>

<master_cv>
{master_cv_content}
</master_cv>

TARGET LANGUAGE / SPELLING: {language}

================================================================
STEP 1 — REQUIREMENT ANALYSIS  (fill "jd_requirement_mapping")
================================================================
Before writing anything, read the job description and list every distinct requirement (8–15 items):
- priority "must_have": explicit requirements / responsibilities.
- priority "nice_to_have": preferred / bonus qualifications.
- priority "domain_keyword": industry-specific terms, standards, regulations or data types named in the JD (e.g. medical coding standards, clinical documents, financial regulations, specific model types). These are the terms that distinguish a tailored CV from a generic one — treat them as top priority whenever the master CV has matching evidence.
- priority "soft_skill": working-style traits (pragmatism, speed, ambiguity, communication, ownership). These are NEVER written into bullets, summary or skills — they may only be addressed in the cover letter.
For each requirement:
- "jd_keywords": the exact words/phrases the JD uses (ATS matches literal strings).
- "cv_evidence": the specific master-CV line(s) that prove it, quoted or closely paraphrased. Search the WHOLE master CV, including every bullet under every role — not just the first few.
- "evidence_role": the [ROLE: ...] key where the evidence lives, or "none".
- "has_evidence": false if the master CV has no genuine evidence. Never stretch unrelated work to fake a match (e.g. publishing a paper is not evidence of "technical documentation" or "literature reviews"; GRPO is not RLHF). cv_evidence must be copied from the master CV — an automated check rejects evidence the master CV does not contain.

================================================================
STEP 2 — BULLET SELECTION & WRITING
================================================================
Each role in the master CV is tagged [ROLE: <json_key>]. For each key, write bullets ONLY from that role's own master-CV bullets.

Selection rules (apply in this order):
1. Rank that role's master bullets by how many jd_requirement_mapping items (with has_evidence = true) they cover. Weight domain_keyword and must_have matches highest.
2. ANY master bullet containing an exact domain_keyword or must_have match from the JD MUST be included — before any bullet that only matches generically. If a role has more such bullets than slots, merge them. It is a hard failure to omit, for example, a bullet that mentions a coding standard, regulation, data type or tool the JD names explicitly.
3. Put the most JD-relevant bullet FIRST in each section.
4. You may merge two related master bullets from the SAME role into one bullet to fit more relevant evidence into the bullet count. Keep each original metric attached to its original claim.
5. Only fill remaining slots with strong generic bullets (scale, metrics, production) after the JD-relevant ones are placed.

Writing rules:
- Format: [Strong past-tense action verb] + [what was built, using the JD's exact terminology where the master CV supports it] + [measurable result from the master CV].
- Mirror JD vocabulary literally when it truthfully RELABELS work already in the master CV. Spell acronyms exactly as the JD does.
  GOOD (relabel): master CV "Implemented ICD-10 code extraction from medical prescription documents" + JD asks for "entity extraction" and "document parsing"
    → "Engineered clinical NLP entity extraction and document parsing pipeline mapping medical prescriptions to ICD-10 codes with 96% accuracy"
  BAD (copying the JD): adding "de-identify video and sensor streams" or "inter-annotator agreement" to a bullet when the master CV never mentions them.
- NEVER copy responsibility sentences or phrase lists from the JD into bullets. Every noun phrase in a bullet must trace back to the master CV.
- NEVER insert soft-skill or trait phrases into bullets (e.g. "demonstrating pragmatism", "under ambiguity", "fast-paced"). Bullets carry hard skills, domain terms and metrics only.
- The first time an important acronym appears in the CV, include both forms once, e.g. "Hierarchical Condition Category (HCC)".
- 20–32 words per bullet. No passive voice, no personal pronouns, no trailing full stop.
- Keep every fact inside its own role AND its own project: a tool, model or metric may only appear in a bullet about the same piece of work the master CV attaches it to (e.g. a framework used for project A must not be credited to project B within the same role).
- Never invent tools, standards, datasets, employers, metrics or responsibilities that are not in the master CV. If the JD asks for something the candidate lacks (has_evidence = false), do NOT imply it in bullets or skills — list it in "gaps" instead.
- "PowerBI" / "Tableau": never in bullets; in "skills" only if the JD names them.

================================================================
SECTION SPECIFICATIONS & EXACT COUNTS
================================================================
"professional_summary": 2 sentences, 35–50 words. Sentence 1: target job title (as worded in the JD) + years/type of experience + core specialisation. Sentence 2: the 4–6 highest-priority JD keywords the candidate has evidence for, tied to concrete proof (e.g. a metric or domain). No clichés ("passionate", "results-driven", "team player").

"awone_data_scientist_points": EXACTLY {c['awone_data_scientist_points']} bullets — source [ROLE: awone_data_scientist_points] (Data Scientist, Awone AI — current role).
"awone_data_science_intern_points": EXACTLY {c['awone_data_science_intern_points']} bullets — source [ROLE: awone_data_science_intern_points] (Awone AI).{genai_note}
"dissertation_project_points": EXACTLY {c['dissertation_project_points']} bullets — source [ROLE: dissertation_project_points] (West Midland Trains consultancy).
"techolution_associate_ai_engineer_points": EXACTLY {c['techolution_associate_ai_engineer_points']} bullets — source [ROLE: techolution_associate_ai_engineer_points] (Associate AI Engineer, Techolution).

"skills": 14–18 entries, most JD-relevant first. Order: (1) domain standards/coding systems/methods from the master CV that the JD also names (e.g. ICD-10, HCC coding, NLP, entity extraction, OCR, computer vision, model evaluation — whichever the JD asks for), (2) JD-matching tools and frameworks, (3) remaining core tools. Use the JD's exact wording for each. Every entry must be a concrete, demonstrated skill from the master CV (a named technique, method or tool, 1–4 words) — no vague category words such as "Databases" or "Data", and never a JD responsibility phrase such as "methodological limitations" or "requirement documents". Data stores go in "databases", not here.
"databases": 3–7 data storage / retrieval technologies from the master CV, ordered by JD relevance.

"achievements": EXACTLY {c['achievements']} bullets.
- Point 1 (MANDATORY, verbatim): "Google Frontier Hackathon: Ranked among top 4 teams presenting a financial optimization engine leveraging Linear Programming at Google London, evaluated by Google engineers and industry panels"
- Point 2: NVIDIA ICETCI Hackathon (3rd place + published paper), phrased to emphasise whatever aspect is most relevant to the JD. Exclude scholarships and course certificates.

"ats_keywords": the 15–25 JD keywords/phrases (exact JD spelling) that now appear somewhere in the summary, bullets or skills. Each one MUST appear as a literal substring of that text (an automated check verifies this) — if you list a keyword, write it in; if the master CV gives no support for it, put it in "gaps" instead.
"gaps": JD requirements with has_evidence = false (short phrases). Can be empty.

"cover_letter": single string, paragraphs separated by "\\n\\n", 300–400 words, signed "Chaitanya Srikanth".
- Para 1: target role + company name + the candidate's single most JD-relevant specialisation.
- Para 2: the 2–3 strongest domain/must-have matches with concrete evidence and metrics (these should be the same JD-specific facts surfaced in the bullets, named explicitly — not vague paraphrases).
- Para 3: production engineering, evaluation and pipeline capabilities tied to the company's product/domain. If there are relevant gaps, briefly and honestly frame how adjacent experience transfers (never claim the gap skill).
- Para 4: confident, concise call to action.

"job_title": exact role title from the JD. If the JD does not state one, write a specific 3–6 word title from its responsibilities (e.g. "Clinical Data & ML Engineer") — never a single generic word like "Engineer".
"company_name": exact hiring company name from the JD.
"job_seniority_level": "Experienced" (>2 yrs required), "Graduate Scheme" (1–2 yrs or graduates), "Entry Level" (<1 yr), "Internship" (explicit intern/co-op role).

================================================================
FINAL SELF-CHECK (do this silently before answering)
================================================================
- Every jd_requirement_mapping item with has_evidence = true (any priority except soft_skill) is visibly covered in the summary, a bullet or skills, using the JD's exact keyword.
- Every entry in ats_keywords appears verbatim in the summary, a bullet or skills.
- Bullet counts match exactly.
- Nothing in the output is absent from the master CV.

Return only the JSON object matching the response schema.
'''
    return main_prompt


class RefinedSections(BaseModel):
    professional_summary: str
    awone_data_scientist_points: List[str]
    awone_data_science_intern_points: List[str]
    dissertation_project_points: List[str]
    techolution_associate_ai_engineer_points: List[str]
    skills: List[str]
    cover_letter: str


REFINE_KEYS = list(RefinedSections.model_fields)


def _ngrams(text, n=4):
    words = re.findall(r"[a-z0-9+\-]+", text.lower())
    return {' '.join(words[i:i + n]) for i in range(len(words) - n + 1)}


def find_jd_copies(llm_json_output, job_description, master_cv_content):
    """Flag bullets containing 4-word JD phrases that do not exist anywhere in the master CV."""
    jd_only = _ngrams(job_description) - _ngrams(master_cv_content)
    flagged = {}
    # The cover letter is expected to echo the JD, so only CV content is checked
    for key in [k for k in REFINE_KEYS if k != 'cover_letter']:
        points = llm_json_output.get(key, [])
        for p in ([points] if isinstance(points, str) else points):
            copied = sorted(_ngrams(p) & jd_only)
            if copied:
                flagged[p] = copied
    return flagged


def evidence_is_real(req, master_cv_content, threshold=0.5):
    """True if most of the requirement's cv_evidence is actually worded like the master CV (catches invented evidence)."""
    # 2-grams tolerate condensed paraphrases of real lines but still reject invented ones
    evidence = _ngrams(req.get('cv_evidence', ''), n=2)
    if not evidence:
        return False
    return len(evidence & _ngrams(master_cv_content, n=2)) / len(evidence) >= threshold


def find_missing_keywords(llm_json_output, master_cv_content):
    """Keywords the CV has genuine evidence for (from the requirement mapping or ats_keywords) that never appear in the CV text."""
    cv_text = ' '.join(
        [llm_json_output.get('professional_summary', '')]
        + [p for key in SECTION_COUNTS for p in llm_json_output.get(key, [])]
        + llm_json_output.get('skills', [])
        + llm_json_output.get('databases', [])
    ).lower()
    reqs = llm_json_output.get('jd_requirement_mapping', [])
    for req in reqs:
        if req.get('has_evidence') and not evidence_is_real(req, master_cv_content):
            print(f"[CHECK] Evidence not found in master CV, treating as a gap: {req.get('requirement')}")
            req['has_evidence'] = False
    missing = []
    for req in reqs:
        if req.get('has_evidence') and req.get('priority') != 'soft_skill':
            absent = [k for k in req.get('jd_keywords', []) if k.lower() not in cv_text]
            if absent:
                missing.append({'keywords': absent, 'cv_evidence': req['cv_evidence'],
                                'evidence_role': req['evidence_role']})

    # ats_keywords the model claimed are present but are not
    already = {k.lower() for m in missing for k in m['keywords']}
    gaps = {g.lower() for g in llm_json_output.get('gaps', [])}
    for kw in llm_json_output.get('ats_keywords', []):
        if kw.lower() in cv_text or kw.lower() in already or kw.lower() in gaps:
            continue
        req = next((r for r in reqs if kw.lower() in (k.lower() for k in r.get('jd_keywords', []))), None)
        if req and not req.get('has_evidence'):
            continue
        missing.append({'keywords': [kw],
                        'cv_evidence': req['cv_evidence'] if req else 'find the supporting line in the master CV',
                        'evidence_role': req['evidence_role'] if req else 'any'})
    return missing


def create_refine_prompt(llm_json_output, master_cv_content, flagged, missing, language):
    current = {k: llm_json_output.get(k) for k in REFINE_KEYS}
    requirements = [
        {k: r.get(k) for k in ('requirement', 'priority', 'jd_keywords', 'has_evidence')}
        for r in llm_json_output.get('jd_requirement_mapping', [])
    ]
    return f'''
You are a meticulous CV fact-checker and ATS editor. A recruiter will interview the candidate on every line of this CV, so any claim not supported by the master CV is a serious failure. Return the corrected sections as JSON matching the response schema.

<master_cv>
{master_cv_content}
</master_cv>

<job_requirements>
{json.dumps(requirements, indent=2, ensure_ascii=False)}
</job_requirements>

<current_draft>
{json.dumps(current, indent=2, ensure_ascii=False)}
</current_draft>

TASK 1 — FACT-CHECK EVERY BULLET (always do this).
Compare each bullet with the master-CV bullets of the same [ROLE: ...] key. Fix:
- Tools, models, frameworks or metrics credited to the wrong project (e.g. a framework from one project attached to a different project in the same role).
- Invented qualifiers or scope not in the master CV (e.g. "integrated knowledge base rules", "across deployment environments", "databases" added to a bullet whose master version does not mention them).
- Soft-skill or working-style phrases ("to ship in weeks", "navigating ambiguity", "demonstrating pragmatism") — remove from bullets, summary and skills.
- Skills entries not demonstrated anywhere in the master CV, or vague category words ("Databases"). Make sure skills still lead with the JD-relevant domain terms and methods the candidate has (e.g. NLP, ICD-10, OCR, computer vision).
- Cover letter: every past-tense claim must be in the master CV (no invented systems such as "multimodal processing systems" unless stated). Forward-looking statements about what the candidate can do are fine. Remove soft-skill boasting such as "shipping velocity".

TASK 2 — RELEVANCE SWAP.
If a role's master CV contains a bullet that matches a must_have or domain_keyword requirement but the draft left it out while including a less relevant bullet, swap it in (or merge two bullets of the same project).

TASK 3 — PHRASES COPIED FROM THE JOB DESCRIPTION (automated check):
{json.dumps(flagged, indent=2, ensure_ascii=False)}
Keep a flagged phrase only if it truthfully relabels something the master CV states for that same work; otherwise rewrite.

TASK 4 — MISSING ATS KEYWORDS (automated check). The candidate has evidence for these, but no keyword appears yet:
{json.dumps(missing, indent=2, ensure_ascii=False)}
Work each listed keyword into the text using its exact spelling (ATS matches literal strings) — in the bullet for its evidence_role, the summary or skills — when the master CV uses that term or a direct synonym for the same work (e.g. evaluation pipelines → "model evaluation", GRPO fine-tuning / Hill Climb framework → "LLM post-training", LangGraph / OpenCode → "agent frameworks", PyTorch / U²-Net → "deep learning"). Rephrase an existing clause; do not add a new activity. Skip the keyword if the master CV does not describe that activity — in particular never claim writing documentation, requirement documents or reports, conducting literature reviews, RLHF, or model alignment unless the master CV says so.

Skills: each entry is a named technique, method or tool (1–4 words) the master CV demonstrates. Remove any entry that is a JD responsibility phrase rather than a skill (e.g. "methodological limitations", "evaluation challenges", "existing industry benchmarks", "requirement documents", "conference contributions").

Rules:
- Keep exactly the same number of bullets per section, 20–32 words each, no trailing full stop, no pronouns, {language} spelling.
- Keep every metric attached to its original claim.
- Leave bullets that pass every check unchanged.
'''


def refine_output(llm_json_output, job_description, master_cv_content, country, counts=SECTION_COUNTS):
    flagged = find_jd_copies(llm_json_output, job_description, master_cv_content)
    missing = find_missing_keywords(llm_json_output, master_cv_content)

    print(f'----------- FACT-CHECK PASS ({len(flagged)} copied-phrase items, {len(missing)} missing keyword groups) ---------')
    language = 'Indian English' if country == 'IND' else 'UK English'
    output = gemini_free.gemini_call(
        prompt = create_refine_prompt(llm_json_output, master_cv_content, flagged, missing, language),
        response_schema = RefinedSections,
    )
    refined = json.loads(output)

    # Only accept a refined section if it kept the required shape — the model sometimes drops bullets
    for key in REFINE_KEYS:
        if key not in refined:
            continue
        if key in counts and len(refined[key]) != counts[key]:
            print(f'[WARN] Refine changed {key} bullet count, keeping original')
            continue
        if key == 'professional_summary' and len(refined[key].split()) < 30:
            print('[WARN] Refined summary too short, keeping original')
            continue
        if key == 'cover_letter' and len(refined[key].split()) < 250:
            print('[WARN] Refined cover letter too short, keeping original')
            continue
        if key == 'skills' and len(refined[key]) < 10:
            print('[WARN] Refined skills list too short, keeping original')
            continue
        llm_json_output[key] = refined[key]

    still_flagged = find_jd_copies(llm_json_output, job_description, master_cv_content)
    for text, phrases in still_flagged.items():
        print(f'[CHECK] Verify this is true for you: "{text}"  (JD phrases: {phrases})')
    return llm_json_output


def clean_output(llm_json_output, counts=SECTION_COUNTS):
    """Enforce formatting rules the LLM sometimes misses."""
    for key in counts:
        points = [html.unescape(p).strip().rstrip('.').strip() for p in llm_json_output.get(key, [])]
        if len(points) != counts[key]:
            print(f'[WARN] {key}: expected {counts[key]} bullets, got {len(points)}')
        llm_json_output[key] = points
    return llm_json_output


def print_ats_report(llm_json_output):
    """Show which JD requirements were matched and whether their keywords made it into the CV text."""
    cv_text = ' '.join(
        [llm_json_output.get('professional_summary', '')]
        + [p for key in SECTION_COUNTS for p in llm_json_output.get(key, [])]
        + llm_json_output.get('skills', [])
        + llm_json_output.get('databases', [])
    ).lower()

    print('\n----------- ATS REQUIREMENT COVERAGE -----------')
    for req in llm_json_output.get('jd_requirement_mapping', []):
        if not req.get('has_evidence'):
            status = 'GAP '
        else:
            found = [k for k in req.get('jd_keywords', []) if k.lower() in cv_text]
            status = 'OK  ' if found else 'MISS'
        print(f"[{status}] ({req.get('priority')}) {req.get('requirement')}")

    keywords = llm_json_output.get('ats_keywords', [])
    missing = [k for k in keywords if k.lower() not in cv_text]
    print(f'\nATS keywords present: {len(keywords) - len(missing)}/{len(keywords)}')
    if missing:
        print(f'Not found in CV text: {", ".join(missing)}')
    if llm_json_output.get('gaps'):
        print(f'Gaps (no CV evidence): {", ".join(llm_json_output["gaps"])}')
    print('------------------------------------------------\n')


def main():
    parser = argparse.ArgumentParser(description='Job Search Automation - Generate tailored CVs')

    parser.add_argument('--country', type=str, required=True, choices=['IND', 'UK'],
                        help='Country code: IND - India, UK - UK')
    parser.add_argument('--dry-run', action='store_true',
                        help='Print the generated JSON and ATS report without saving documents')
    parser.add_argument('--genai', type=str, default='auto', choices=['auto', 'on', 'off'],
                        help=f'Use {GENAI_RESEARCH_POINTS} Awone AI bullets for GenAI/agentic roles (auto: detect from JD)')
    args = parser.parse_args()

    with open(Config.JOB_DESCRIPTION_PATH, 'r', encoding='utf-8') as file:
        job_description = file.read()

    with open(Config.MASTER_CV_PATH, 'r', encoding='utf-8') as file:
        master_cv_content = file.read()

    counts, is_genai = get_section_counts(job_description, args.genai)
    prompt = create_prompt(job_description, master_cv_content, args.country, counts, is_genai)
    for attempt in range(1, GENERATION_ATTEMPTS + 1):
        print(f'----------- API CALL in progress (Country: {args.country}, attempt {attempt}) ---------')
        output = gemini_free.gemini_call(prompt = prompt, response_schema = CVOutput)

        # Strip markdown code fences (```json ... ``` or ``` ... ```) if present
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", output)
        json_str = match.group(1).strip() if match else output.strip()

        llm_json_output = json.loads(json_str)
        wrong_counts = [k for k, n in counts.items() if len(llm_json_output.get(k, [])) != n]
        if not wrong_counts:
            break
        print(f'[WARN] Wrong bullet counts in {wrong_counts}')

    llm_json_output = refine_output(llm_json_output, job_description, master_cv_content, args.country, counts)
    llm_json_output = clean_output(llm_json_output, counts)
    print_ats_report(llm_json_output)

    if args.dry_run:
        print(json.dumps(llm_json_output, indent=4, ensure_ascii=False))
        return

    save_cv(llm_json_output, country = args.country)


if __name__ == '__main__':
    main()
