"""
Stage 1 of the trusted job filter: extract structured fields from a job
description and verify them against the source text with Guardrails AI.

Pipeline per job:
1. LLM extracts JobFields from the raw JD (Guard.for_pydantic forces valid
   JSON matching the schema, re-asking on malformed output).
2. ProvenanceNLI verifies each extracted field is entailed by the JD text
   (local NLI model, no API calls). Any field the JD does not support is
   reported and treated as unverified -> fail closed.

Install once:
    pip install guardrails-ai guardrails-ai-provenance-nli sentence-transformers
    python -m guardrails_ai.provenance_nli.post_install   # downloads the NLI model
"""
from typing import Callable, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Extraction schema
# ---------------------------------------------------------------------------

class JobFields(BaseModel):
    """Structured fields extracted from one job description."""
    experience_years_min: Optional[int] = Field(
        default=None,
        description="Minimum years of experience stated in the JD, or null if not stated",
    )
    experience_years_max: Optional[int] = Field(
        default=None,
        description="Maximum years of experience stated (e.g. upper bound of '5-8 years'), or null",
    )
    role: str = Field(description="Job title as written in the JD")
    tech_requirements: list[str] = Field(
        description="Core required technologies/skills (not nice-to-haves)"
    )
    location: Optional[str] = Field(
        default=None, description="Job location / remote status, or null if not stated"
    )
    min_pay: Optional[int] = Field(
        default=None, description="Minimum pay in the stated currency, or null if not stated"
    )


EXTRACTION_PROMPT_TEMPLATE = """\
Extract structured fields from the job description below.

Rules:
- Copy values from the text only. If a field is not stated, use null.
- Do not infer or guess numbers (experience, pay). Only what is written.
- For a range like "5-8 years": experience_years_min=5, experience_years_max=8.
- Titles like "Senior"/"Lead"/"Staff" do NOT count as years of experience; \
only use explicit year numbers if present.
- tech_requirements: only CORE required skills. Skip "nice to have", \
"preferred", "plus", "bonus" items.
- experience: if the JD gives no explicit years, leave both fields null \
(the experience will be inferred from the title later).

Job description:
{job_description}
"""


class ExtractionResult:
    """Outcome of extract + verify for one job."""

    def __init__(self, fields: Optional[JobFields], verified_fields: set,
                 unverified_fields: dict, raw_output: str):
        self.fields = fields
        self.verified_fields = verified_fields
        self.unverified_fields = unverified_fields
        self.raw_output = raw_output

    @property
    def is_trusted(self) -> bool:
        """Trusted only if extraction succeeded and every non-null field
        is supported by the JD text (fail closed)."""
        if self.fields is None:
            return False
        if self.unverified_fields:
            return False
        return True


# ---------------------------------------------------------------------------
# Guard setup
# ---------------------------------------------------------------------------

def get_extraction_guard():
    """Guard that forces the LLM output into the JobFields schema."""
    from guardrails import Guard
    return Guard.for_pydantic(output_class=JobFields)


_NLI_SENTENCE_MODEL = None


def _get_embed_function():
    """Lazy-load the sentence-transformer used to chunk/index the JD."""
    global _NLI_SENTENCE_MODEL
    import numpy as np
    if _NLI_SENTENCE_MODEL is None:
        from sentence_transformers import SentenceTransformer
        _NLI_SENTENCE_MODEL = SentenceTransformer("paraphrase-MiniLM-L6-v2")

    def embed_function(sources: list) -> "np.ndarray":
        return _NLI_SENTENCE_MODEL.encode(sources)

    return embed_function


def _get_nli_guard():
    """Guard wrapping the local ProvenanceNLI validator."""
    from guardrails import Guard
    from guardrails_ai.provenance_nli import ProvenanceNLI
    return Guard().use(
        ProvenanceNLI(
            model_name="ynie/roberta-large-snli_mnli_fever_anli_R1_R2_R3-nli",
            model_checkpoint_path="saved_models/best_model/model.pt",
            on_fail="exception",
        )
    )


# ---------------------------------------------------------------------------
# Field <-> sentence helpers
# ---------------------------------------------------------------------------

def _field_to_sentence(name: str, value) -> Optional[str]:
    """Serialize one extracted field as a plain factual sentence the NLI
    model can check for entailment against the JD."""
    if value is None or value == []:
        return None
    if name == "experience_years_min":
        return f"The job requires at least {value} years of experience."
    if name == "experience_years_max":
        return f"The job requires up to {value} years of experience."
    if name == "role":
        return f"The job title is {value}."
    if name == "tech_requirements":
        return f"The job requires these technologies: {', '.join(value)}."
    if name == "location":
        return f"The job location is {value}."
    if name == "min_pay":
        return f"The job offers a minimum pay of {value}."
    return None


def _iter_field_sentences(fields: JobFields):
    """Yield (field_name, sentence) for every non-empty field."""
    data = fields.model_dump()
    for name in ("experience_years_min", "experience_years_max", "role",
                 "tech_requirements", "location", "min_pay"):
        sentence = _field_to_sentence(name, data[name])
        if sentence is not None:
            yield name, sentence


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_job_fields(job_description: str, llm_api: Optional[Callable] = None) -> Optional[JobFields]:
    """Step 1: LLM extraction, schema-forced via Guard.for_pydantic."""
    if llm_api is None:
        from llm_call.gemini_free import gemini_call
        llm_api = gemini_call

    prompt = EXTRACTION_PROMPT_TEMPLATE.format(
        job_description=job_description.strip()
    ) + "\n\n${gr.complete_json_suffix_v2}"

    guard = get_extraction_guard()
    outcome = guard(llm_api, messages=[{"role": "user", "content": prompt}], num_reasks=2)
    return JobFields(**outcome.validated_output)


def verify_extraction(job_description: str, fields: JobFields,
                      min_confidence: float = 0.5) -> dict:
    """Step 2: ProvenanceNLI check of every field against the JD.

    Returns {"verified": set of field names, "unverified": {name: error}}.
    """
    import nltk
    try:
        nltk.data.find("tokenizers/punkt")
    except LookupError:
        nltk.download("punkt", quiet=True)

    nli_guard = _get_nli_guard()
    metadata = {
        "sources": [job_description],
        "embed_function": _get_embed_function(),
    }

    verified, unverified = set(), {}
    for name, sentence in _iter_field_sentences(fields):
        try:
            nli_guard.validate(sentence, metadata=metadata)
            verified.add(name)
        except Exception as e:
            unverified[name] = str(e)[:200]
    return {"verified": verified, "unverified": unverified}


def extract_and_verify(job_description: str, llm_api: Optional[Callable] = None) -> ExtractionResult:
    """Full stage 1 for one job. Returns an ExtractionResult; check
    .is_trusted before feeding .fields into the Python filter."""
    raw = ""
    try:
        fields = extract_job_fields(job_description, llm_api=llm_api)
    except Exception as e:
        return ExtractionResult(None, set(), {"extraction": str(e)[:200]}, "")

    raw = fields.model_dump_json()
    result = verify_extraction(job_description, fields)
    return ExtractionResult(fields, result["verified"], result["unverified"], raw)


# ---------------------------------------------------------------------------
# Smoke test: python -m job_search.extraction "<jd text>"
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        jd = sys.argv[1]
    else:
        jd = """
        Senior Machine Learning Engineer
        We are looking for a Senior ML Engineer with 5-8 years of experience.
        Must have strong Python, PyTorch and MLOps experience (Kubernetes, Terraform).
        Location: London, UK (hybrid). Salary: GBP 80,000+ per year.
        """
    result = extract_and_verify(jd)
    print("trusted:", result.is_trusted)
    print("fields:", result.fields)
    print("verified:", result.verified_fields)
    print("unverified:", result.unverified_fields)
