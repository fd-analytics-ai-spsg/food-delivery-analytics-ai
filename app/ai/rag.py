
import os
import math
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.cloud import bigquery

load_dotenv()

# Configuration
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT", "fd-analytics-ai-spsg26")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "asia-south1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "gemini-embedding-001"
)

EMBEDDINGS_TABLE = f"{PROJECT_ID}.fd_ai.review_embeddings"
REVIEWS_TABLE = f"{PROJECT_ID}.fd_raw.reviews"

TOP_K = 5
EMBEDDING_DIMENSION = 768

if not PROJECT_ID:
    raise ValueError("GOOGLE_CLOUD_PROJECT is missing from .env")

# Clients
bq_client = bigquery.Client(project=PROJECT_ID)

gemini_client = genai.Client(
    vertexai=True,
    project=PROJECT_ID,
    location=LOCATION
)


def get_embedding(text):
    """Convert text into an embedding vector."""

    response = gemini_client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBEDDING_DIMENSION
        )
    )

    return list(response.embeddings[0].values)


def cosine_similarity(vector_a, vector_b):
    """Calculate cosine similarity between two vectors."""

    if len(vector_a) != len(vector_b):
        return -1

    dot_product = sum(a * b for a, b in zip(vector_a, vector_b))

    norm_a = math.sqrt(sum(a * a for a in vector_a))
    norm_b = math.sqrt(sum(b * b for b in vector_b))

    if norm_a == 0 or norm_b == 0:
        return 0

    return dot_product / (norm_a * norm_b)


def retrieve_reviews(question, top_k=TOP_K):
    """Retrieve the most semantically relevant reviews."""

    # Verify the embedding table schema.
    table = bq_client.get_table(EMBEDDINGS_TABLE)
    field_names = {field.name for field in table.schema}

    required_fields = {"review_id", "embedding"}

    if not required_fields.issubset(field_names):
        raise ValueError(
            "Unexpected review_embeddings schema. "
            "Expected review_id and embedding columns. "
            f"Found: {sorted(field_names)}"
        )

    question_embedding = get_embedding(question)

    query = f"""
        SELECT
            CAST(review_id AS STRING) AS review_id,
            embedding
        FROM `{EMBEDDINGS_TABLE}`
        WHERE embedding IS NOT NULL
    """

    rows = bq_client.query(query).result()

    scored_reviews = []

    for row in rows:
        stored_embedding = row.embedding

        if not stored_embedding:
            continue

        similarity = cosine_similarity(
            question_embedding,
            list(stored_embedding)
        )

        scored_reviews.append({
            "review_id": row.review_id,
            "similarity": similarity
        })

    scored_reviews.sort(
        key=lambda item: item["similarity"],
        reverse=True
    )

    selected = scored_reviews[:top_k]

    if not selected:
        return []

    review_ids = [item["review_id"] for item in selected]

    # Retrieve the original review text.
    review_query = f"""
        SELECT
            CAST(review_id AS STRING) AS review_id,
            comment
        FROM `{REVIEWS_TABLE}`
        WHERE CAST(review_id AS STRING) IN UNNEST(@review_ids)
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ArrayQueryParameter(
                "review_ids", "STRING", review_ids
            )
        ]
    )

    review_rows = bq_client.query(
        review_query,
        job_config=job_config
    ).result()

    review_lookup = {
        row.review_id: row.comment
        for row in review_rows
    }

    results = []

    for item in selected:
        review_text = review_lookup.get(item["review_id"])

        if review_text:
            results.append({
                "review_id": item["review_id"],
                "review": review_text,
                "similarity": round(item["similarity"], 4)
            })

    return results


def build_context(reviews):
    """Prepare retrieved reviews for Gemini."""

    if not reviews:
        return "No relevant customer reviews were found."

    context = []

    for index, item in enumerate(reviews, start=1):
        context.append(
            f"Review {index}: {item['review']}"
        )

    return "\n".join(context)


def generate_answer(question, context):
    """Generate an answer grounded in retrieved reviews."""

    prompt = f"""
You are an AI customer feedback analyst for a food delivery platform.

Answer the user's question using ONLY the customer reviews
provided below.

Instructions:
- Identify relevant customer feedback.
- Look for recurring complaints and positive experiences.
- Do not invent statistics or customer opinions.
- If the reviews do not contain enough information, say so.
- Explain your findings clearly and concisely.

CUSTOMER REVIEWS:
{context}

USER QUESTION:
{question}

ANSWER:
"""

    response = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2
        )
    )

    return response.text or "Unable to generate an answer."


def answer_review_question(question):
    """Complete RAG pipeline."""

    reviews = retrieve_reviews(question)

    context = build_context(reviews)

    answer = generate_answer(question, context)

    return {
        "method": "RAG",
        "question": question,
        "answer": answer,
        "sources": reviews
    }

def ask_reviews(question):
    """Public entry point for asking questions about customer reviews."""
    return answer_review_question(question)


if __name__ == "__main__":
    question = input("Ask a question about customer reviews: ")

    result = answer_review_question(question)

    print("\nANSWER:")
    print(result["answer"])

    print("\nSOURCE REVIEWS:")

    for source in result["sources"]:
        print(
            f"\nReview ID: {source['review_id']}"
            f"\nSimilarity: {source['similarity']}"
            f"\nReview: {source['review']}"
        )
