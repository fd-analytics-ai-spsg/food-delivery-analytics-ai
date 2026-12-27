import os

from dotenv import load_dotenv
from google import genai
from google.cloud import bigquery
from google.genai import types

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
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
EMBEDDING_DIMENSION = 768
TOP_K = 8


def _get_clients(bq=None, ai=None):
    if bq is None:
        bq = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    if ai is None:
        ai = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)
    return bq, ai


def ask_reviews(question, bq=None, ai=None):
    """Return (answer, list of reviews used)."""
    bq, ai = _get_clients(bq, ai)

    qvec = ai.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=question,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBEDDING_DIMENSION,
        ),
    ).embeddings[0].values

    sql_search = f"""
        SELECT base.review_id, distance
        FROM VECTOR_SEARCH(
            TABLE `{PROJECT_ID}.fd_ai.review_embeddings`,
            'embedding',
            (SELECT @qvec AS embedding),
            top_k => {TOP_K},
            distance_type => 'COSINE'
        )
        ORDER BY distance
    """
    search_cfg = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ArrayQueryParameter("qvec", "FLOAT64", list(qvec))]
    )
    matched = list(bq.query(sql_search, job_config=search_cfg))
    if not matched:
        return "I couldn't find any reviews about that.", []

    review_ids = [str(row.review_id) for row in matched]
    sql_reviews = f"""
        SELECT review_id, review_text, rating, city, review_date
        FROM `{PROJECT_ID}.fd_marts.mart_review_insights`
        WHERE CAST(review_id AS STRING) IN UNNEST(@review_ids)
        LIMIT {TOP_K}
    """
    fetch_cfg = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ArrayQueryParameter("review_ids", "STRING", review_ids)
        ]
    )
    reviews = list(bq.query(sql_reviews, job_config=fetch_cfg))
    if not reviews:
        return "I couldn't find any matching review details.", []

    context = "\n".join(
        f"[{r.review_id}] ({r.city}, {r.rating} stars) {r.review_text}"
        for r in reviews
    )
    prompt = (
        "Answer the question using ONLY the customer reviews below. "
        "Cite the review IDs you used in square brackets. If the "
        "reviews don't answer the question, say so.\n\n"
        f"Question: {question}\n\nReviews:\n{context}"
    )
    answer = (
        ai.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2),
        ).text
        or "Unable to generate an answer."
    )
    return answer, reviews
