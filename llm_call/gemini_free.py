import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import errors
from llm_call import glm_api

load_dotenv()

client = genai.Client(
    api_key=os.environ.get("GEMINI_API_KEY")
)

DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
FALLBACK_MODELS = ["gemini-3.5-flash-lite"]
PRIMARY_ATTEMPTS = 2
RETRY_WAIT_SECONDS = 5


def gemini_call(prompt, response_schema=None, model=DEFAULT_MODEL):
    config = {
        # Low temperature keeps the model anchored to the JD/CV instead of drifting into generic phrasing
        'temperature': 0.3,
        'max_output_tokens': 65536,
        'top_p': 0.9,
    }
    if response_schema is not None:
        # Native JSON mode: guarantees parseable JSON matching the schema
        config['response_mime_type'] = 'application/json'
        config['response_schema'] = response_schema

    # Retry the main model on overload (503) / rate limit (429), then the lite model, then GLM
    attempts = [model] * PRIMARY_ATTEMPTS + [m for m in FALLBACK_MODELS if m != model]
    for i, m in enumerate(attempts):
        try:
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=config,
            )
            print(f'[LOG] Generated with {m}')
            return response.text
        except errors.APIError as e:
            if e.code not in (429, 503):
                raise
            if i == len(attempts) - 1:
                print(f'[WARN] {m} unavailable ({e.code}), falling back to {glm_api.GLM_MODEL}')
                return glm_api.glm_json_call(prompt, response_schema)
            print(f'[WARN] {m} unavailable ({e.code}), next attempt: {attempts[i + 1]}')
            time.sleep(RETRY_WAIT_SECONDS)
