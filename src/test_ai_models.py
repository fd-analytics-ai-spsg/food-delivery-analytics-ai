
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "asia-south1")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")

if not PROJECT_ID:
    raise ValueError("GOOGLE_CLOUD_PROJECT is missing from .env")

client = genai.Client(
    vertexai=True,
    project="fd-analytics-ai-spsg26",
    location="global"
)

print("\n--- Testing Gemini ---")

response = client.models.generate_content(
    model=GEMINI_MODEL,
    contents="Explain how a food delivery analytics platform works in two sentences."
)

print("Gemini response:")
print(response.text)

print("\n--- Testing Embedding Model ---")

embedding_response = client.models.embed_content(
    model=EMBEDDING_MODEL,
    contents="Food delivery customer satisfaction and order performance",
    config=types.EmbedContentConfig(
        task_type="RETRIEVAL_DOCUMENT",
        output_dimensionality=768
    )
)

embedding = embedding_response.embeddings[0].values

print("Embedding generated successfully!")
print("Embedding dimensions:", len(embedding))
print("First 10 values:", embedding[:10])

print("\nAll Python AI tests completed.")
