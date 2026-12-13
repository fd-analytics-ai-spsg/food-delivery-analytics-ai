import json
import os
import uuid
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path

from dotenv import load_dotenv
from google import genai.\.venv312\Scripts\Activate.ps1
from google.cloud import bigquery
from google.genai import types


# --------------------------------------------------
# 1. Configuration
# --------------------------------------------------

PROJECT_ID = None
LOCATION = None
MODEL = None

load_dotenv()

PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "global")
MODEL = os.getenv("GEMINI_MODEL")

if not PROJECT_ID or not MODEL:
    raise ValueError(
        "Set GOOGLE_CLOUD_PROJECT and GEMINI_MODEL in your .env file."
    )

SOURCE_TABLE = f"{PROJECT_ID}.fd_raw.reviews"
DEST_TABLE = f"{PROJECT_ID}.fd_ai.review_tags"

BATCH_SIZE = 25

TOPICS = [
    "food quality",
    "delivery",
    "pricing",
    "service",
    "packaging",
    "other",
]

SENTIMENTS = ["positive", "neutral", "negative"]


# --------------------------------------------------
# 2. Initialize clients
# --------------------------------------------------

bq_client = bigquery.Client(project=PROJECT_ID)

gemini_client = genai.Client(
    vertexai=True,
    project=PROJECT_ID,
    location=LOCATION,
)

BQ_LOCATION = bq_client.get_dataset(
    f"{PROJECT_ID}.fd_ai"
).location

PROMPT_PATH = (
    Path(__file__).resolve().parent
    / "ai"
    / "prompts"
    / "tagging_prompt.txt"
)

with open(PROMPT_PATH, "r", encoding="utf-8") as file:
    BASE_PROMPT = file.read()


# --------------------------------------------------
# 3. Create destination table if necessary
# --------------------------------------------------

def create_destination_table():
    query = f"""
    CREATE TABLE IF NOT EXISTS `{DEST_TABLE}` (
        review_id STRING NOT NULL,
        sentiment STRING NOT NULL,
        Topic STRING NOT NULL,
        model STRING NOT NULL,
        tagged_at TIMESTAMP NOT NULL
    )
    """

    bq_client.query(
        query,
        location=BQ_LOCATION
    ).result()

    print("Destination table is ready.")


# --------------------------------------------------
# 4. Fetch untagged reviews
# --------------------------------------------------

def fetch_untagged_reviews():

    query = f"""
    SELECT
        CAST(r.review_id AS STRING) AS review_id,
        COALESCE(r.comment, '') AS comment
    FROM `{SOURCE_TABLE}` AS r
    WHERE r.review_id IS NOT NULL
      AND NOT EXISTS (
          SELECT 1
          FROM `{DEST_TABLE}` AS t
          WHERE t.review_id = CAST(r.review_id AS STRING)
      )
    ORDER BY r.review_id
    """

    return bq_client.query(
        query,
        location=BQ_LOCATION
    ).result(page_size=1000)


# --------------------------------------------------
# 5. Send one batch to Gemini
# --------------------------------------------------

def tag_batch(reviews):

    review_data = [
        {
            "review_id": str(review["review_id"]),
            "comment": review["comment"],
        }
        for review in reviews
    ]

    prompt = f"""
{BASE_PROMPT}

IMPORTANT OUTPUT REQUIREMENTS:

Return ONLY a valid JSON array.
Do not include Markdown fences or explanations.

Each object must contain exactly:
- review_id
- sentiment
- Topic

sentiment must be one of:
positive, neutral, negative

Topic must be one of:
food quality, delivery, pricing, service, packaging, other

If the comment is empty or contains no meaningful review,
use sentiment "neutral" and Topic "other".

Return exactly one result for every supplied review.
Do not change or invent review IDs.

REVIEWS:
{json.dumps(review_data, ensure_ascii=False)}
"""

    response = gemini_client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0,
        ),
    )

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    results = json.loads(response.text)

    if not isinstance(results, list):
        raise ValueError("Gemini response must be a JSON array.")

    return validate_results(results, review_data)


# --------------------------------------------------
# 6. Validate Gemini response
# --------------------------------------------------

def validate_results(results, reviews):

    expected_ids = {
        str(review["review_id"])
        for review in reviews
    }

    actual_ids = []

    for result in results:

        if not isinstance(result, dict):
            raise ValueError("Invalid result object.")

        if set(result.keys()) != {
            "review_id", "sentiment", "Topic"
        }:
            raise ValueError("Unexpected or missing JSON fields.")

        result["review_id"] = str(result["review_id"])
        actual_ids.append(result["review_id"])

        if result["Topic"] not in TOPICS:
            raise ValueError(
                f"Invalid topic: {result['Topic']}"
            )

        if result["sentiment"] not in SENTIMENTS:
            raise ValueError(
                f"Invalid sentiment: {result['sentiment']}"
            )

    if len(actual_ids) != len(expected_ids):
        raise ValueError("Incorrect number of results.")

    if len(set(actual_ids)) != len(actual_ids):
        raise ValueError("Duplicate review IDs in Gemini response.")

    if set(actual_ids) != expected_ids:
        raise ValueError("Missing or unexpected review IDs.")

    return results


# --------------------------------------------------
# 7. Save batch to BigQuery safely
# --------------------------------------------------

def save_batch(results):

    tagged_at = datetime.now(timezone.utc).isoformat()

    rows = [
        {
            "review_id": result["review_id"],
            "sentiment": result["sentiment"],
            "Topic": result["Topic"],
            "model": MODEL,
            "tagged_at": tagged_at,
        }
        for result in results
    ]

    # Create a unique staging table for this batch.
    staging_table = (
        f"{PROJECT_ID}.fd_ai._review_tags_stage_{uuid.uuid4().hex}"
    )

    schema = [
        bigquery.SchemaField("review_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("sentiment", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("Topic", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("model", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("tagged_at", "TIMESTAMP", mode="REQUIRED"),
    ]

    job_config = bigquery.LoadJobConfig(
        schema=schema,
        write_disposition="WRITE_TRUNCATE",
    )

    try:
        load_job = bq_client.load_table_from_json(
            rows,
            staging_table,
            job_config=job_config,
            location=BQ_LOCATION,
        )
        load_job.result()

        merge_query = f"""
        MERGE `{DEST_TABLE}` AS target
        USING `{staging_table}` AS source
        ON target.review_id = source.review_id

        WHEN NOT MATCHED THEN
          INSERT (
              review_id,
              sentiment,
              Topic,
              model,
              tagged_at
          )
          VALUES (
              source.review_id,
              source.sentiment,
              source.Topic,
              source.model,
              source.tagged_at
          )
        """

        bq_client.query(
            merge_query,
            location=BQ_LOCATION,
        ).result()

    finally:
        bq_client.delete_table(
            staging_table,
            not_found_ok=True,
        )

    print(f"Saved {len(rows)} review results to BigQuery.")


# --------------------------------------------------
# 8. Main processing loop
# --------------------------------------------------

def main():

    create_destination_table()

    reviews = iter(fetch_untagged_reviews())

    batch_number = 0
    total_processed = 0

    while True:

        batch = list(islice(reviews, BATCH_SIZE))

        if not batch:
            break

        batch_number += 1

        print(
            f"\nProcessing batch {batch_number}: "
            f"{len(batch)} reviews"
        )

        results = tag_batch(batch)

        save_batch(results)

        total_processed += len(results)

    print("\n--------------------------------")
    print("TAGGING COMPLETED")
    print(f"Total reviews tagged: {total_processed}")
    print(f"Model used: {MODEL}")
    print("--------------------------------")


if __name__ == "__main__":
    main()
>>>>>>> 1658499 (Update review tagging script)
