import os
from pathlib import Path
from dotenv import load_dotenv
from azure.ai.inference import ChatCompletionsClient
from azure.ai.inference.models import SystemMessage, UserMessage
from azure.core.credentials import AzureKeyCredential

# Load .env from the project root (one level up from this file)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

endpoint = "https://models.github.ai/inference"
model = "openai/gpt-4.1"
token = os.getenv("GITHUB_TOKEN")

client = ChatCompletionsClient(
    endpoint=endpoint,
    credential=AzureKeyCredential(token),
)


def git_llama_call(prompt):
    response = client.complete(
        messages=[
            SystemMessage(""),
            UserMessage(prompt),
        ],
        temperature=0.6,
        top_p=0.1,
        max_tokens=2048,
        model=model
    )

    return str(response.choices[0].message.content)
