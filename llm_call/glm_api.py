import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Z.ai exposes GLM through an OpenAI-compatible endpoint
client = OpenAI(
    api_key=os.environ.get("Z_AI"),
    base_url="https://api.z.ai/api/paas/v4/",
)

GLM_MODEL = os.environ.get("GLM_MODEL", "glm-5.3-flash")


def glm_json_call(prompt, response_schema=None):
    """Backup for gemini_call: returns a JSON string, constrained to the pydantic schema when given."""
    system = "Respond with a single JSON object only."
    if response_schema is not None:
        schema = response_schema.model_json_schema()
        response_format = {
            "type": "json_schema",
            "json_schema": {"name": response_schema.__name__, "schema": schema},
        }
        # Also state the schema in the prompt in case the endpoint treats json_schema as best-effort
        system += f"\nThe JSON object must follow this JSON schema exactly:\n{json.dumps(schema)}"
    else:
        response_format = {"type": "json_object"}

    completion = client.chat.completions.create(
        model=GLM_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        temperature=0.3,
        max_tokens=32768,
        response_format=response_format,
    )
    print(f'[LOG] Generated with {GLM_MODEL}')
    return completion.choices[0].message.content
