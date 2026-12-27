import os
from enum import Enum

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()

PROJECT_ID = (
    os.getenv("GCP_PROJECT")
    or os.getenv("GOOGLE_CLOUD_PROJECT")
    or "fd-analytics-ai-spsg26"
)
LOCATION = (
    os.getenv("GCP_LOCATION")
    or os.getenv("GOOGLE_CLOUD_LOCATION")
    or "asia-south1"
)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


class Path(str, Enum):
    NUMBERS = "numbers"
    REVIEWS = "reviews"
    BOTH = "both"


class Route(BaseModel):
    path: Path


ROUTER_PROMPT = """Decide how to answer a question about a food delivery app.
numbers: needs counts, totals, averages, rates or rankings from the data.
reviews: needs what customers said (complaints, praise, reasons).
both: needs numbers AND what customers said.
Listing or counting reviews (for example, one restaurant's reviews) is numbers.
Question: {question}"""


def _get_ai_client(ai=None):
    if ai is not None:
        return ai
    return genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)


def route(question, ai=None):
    """Classify a question and return 'numbers', 'reviews', or 'both'."""
    client = _get_ai_client(ai)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=ROUTER_PROMPT.format(question=question),
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=Route,
        ),
    )
    if response.parsed is not None:
        return response.parsed.path.value
    raise ValueError("Question classification returned no result.")
