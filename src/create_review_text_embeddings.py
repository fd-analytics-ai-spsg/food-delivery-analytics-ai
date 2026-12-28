"""Repair missing exact-text review vectors without changing the legacy tables.

Run --check to inspect coverage, then --apply to generate missing vectors and
publish the dedicated compact source. Local checkpoints are ignored by Git.
"""
import argparse
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .review_cloud import ROOT, config, new_client
else:
    from review_cloud import ROOT, config, new_client

MODEL = "gemini-embedding-001"
DIMENSIONS = 768
EXPECTED_TEXTS = 294
DESTINATION = "fd_ai.review_text_embeddings_compact"
MAX_BYTES = 1_000_000_000
TASK_TYPE = "RETRIEVAL_DOCUMENT"


def valid_vector(vector):
    return (
        isinstance(vector, (tuple, list))
        and len(vector) == DIMENSIONS
        and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v) for v in vector)
        and any(v != 0 for v in vector)
    )


def make_row(text, vector, embedded_at, source):
    if not isinstance(text, str) or not text.strip() or not valid_vector(vector):
        raise ValueError("Invalid review text or embedding.")
    if source not in {"legacy", "generated"}:
        raise ValueError("Unknown embedding source.")
    if isinstance(embedded_at, datetime):
        embedded_at = embedded_at.isoformat()
    if not isinstance(embedded_at, str):
        raise ValueError("Embedding timestamp is missing.")
    stamp = datetime.fromisoformat(embedded_at.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Embedding timestamp must include a timezone.")
    return {"review_text": text, "embedding": list(vector), "model": MODEL,
            "embedded_at": stamp.isoformat(), "source": source}


def validated_rows(rows, expected):
    result = {}
    for row in rows:
        text = row["review_text"]
        if text not in expected:
            raise ValueError("Unexpected text in compact source or checkpoint.")
        if row["model"] != MODEL:
            raise ValueError("Unexpected embedding model.")
        if text in result:
            raise ValueError("Duplicate text in compact source or checkpoint.")
        result[text] = make_row(text, row["embedding"], row["embedded_at"], row["source"])
    return result


def load_checkpoint(path, metadata, expected):
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload["metadata"] != metadata:
        raise ValueError("Checkpoint settings differ; move the checkpoint aside before retrying.")
    return validated_rows(payload["rows"], expected)


def save_checkpoint(path, metadata, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"metadata": metadata, "rows": list(rows.values())},
                               ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def merge_rows(*mappings):
    """Prefer earlier validated sources and never replace their vectors."""
    result = {}
    for mapping in mappings:
        for text, row in mapping.items():
            result.setdefault(text, row)
    return result


def generate_vector(client, text, retries=5):
    from google.genai import errors, types
    for attempt in range(retries):
        try:
            response = client.models.embed_content(
                model=MODEL, contents=text,
                config=types.EmbedContentConfig(
                    task_type=TASK_TYPE, output_dimensionality=DIMENSIONS))
            embeddings = response.embeddings or []
            if len(embeddings) != 1 or not valid_vector(embeddings[0].values):
                raise ValueError("Model did not return one valid 768-dimensional vector.")
            if getattr(getattr(embeddings[0], "statistics", None), "truncated", False):
                raise ValueError("Model truncated a review; check the source text.")
            return embeddings[0].values
        except errors.APIError as exc:
            if getattr(exc, "code", None) not in {429, 500, 502, 503, 504} or attempt == retries - 1:
                raise
            delay = min(60, 2 ** (attempt + 1))
            print(f"Temporary API error; retrying in {delay}s.", flush=True)
            time.sleep(delay)


def query(bq, sql):
    from google.cloud import bigquery
    return list(bq.query(sql, location=bq.location,
                         job_config=bigquery.QueryJobConfig(
                             maximum_bytes_billed=MAX_BYTES)).result())


def get_expected(bq, project):
    rows = query(bq, f"""
        SELECT DISTINCT review_text
        FROM `{project}.fd_marts.mart_review_insights`
        WHERE review_text IS NOT NULL
        ORDER BY review_text
    """)
    texts = [row.review_text for row in rows]
    if len(texts) != EXPECTED_TEXTS or any(not t.strip() for t in texts):
        raise RuntimeError(f"Expected {EXPECTED_TEXTS} non-empty distinct texts, found {len(texts)}. Stop and verify source.")
    return set(texts)


def get_legacy(bq, project, expected):
    rows = query(bq, f"""
        SELECT m.review_text, e.embedding, e.embedded_at
        FROM `{project}.fd_ai.review_embeddings` e
        JOIN `{project}.fd_marts.mart_review_insights` m
          ON CAST(e.review_id AS STRING) = CAST(m.review_id AS STRING)
        WHERE m.review_text IS NOT NULL
          AND e.model = '{MODEL}'
          AND e.embedded_at IS NOT NULL
          AND ARRAY_LENGTH(e.embedding) = {DIMENSIONS}
          AND NOT EXISTS (SELECT 1 FROM UNNEST(e.embedding) v
                          WHERE v IS NULL OR IS_NAN(v) OR IS_INF(v))
          AND EXISTS (SELECT 1 FROM UNNEST(e.embedding) v WHERE v != 0)
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY m.review_text ORDER BY e.embedded_at DESC, m.review_id
        ) = 1
    """)
    return validated_rows(
        (make_row(row.review_text, row.embedding, row.embedded_at, "legacy")
         for row in rows), expected)


def compact_schema():
    from google.cloud import bigquery
    return [
        bigquery.SchemaField("review_text", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("embedding", "FLOAT64", mode="REPEATED"),
        bigquery.SchemaField("model", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("embedded_at", "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("source", "STRING", mode="REQUIRED"),
    ]


def get_compact(bq, destination, expected):
    from google.api_core.exceptions import NotFound
    try:
        table = bq.get_table(destination)
    except NotFound:
        return {}
    def signature(schema):
        return [(field.name, field.field_type.replace("FLOAT64", "FLOAT"), field.mode)
                for field in schema]
    if table.table_type != "TABLE" or signature(table.schema) != signature(compact_schema()):
        raise RuntimeError("Compact destination has an unexpected type/schema; refusing to overwrite it.")
    rows = query(bq, f"SELECT review_text, embedding, model, embedded_at, source FROM `{destination}`")
    return validated_rows((dict(row.items()) for row in rows), expected)


def publish(bq, destination, rows, expected):
    from google.cloud import bigquery
    verified = validated_rows(rows.values(), expected)
    if set(verified) != expected:
        raise RuntimeError("Refusing to publish incomplete embedding coverage.")
    job_config = bigquery.LoadJobConfig(
        schema=compact_schema(),
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE)
    job = bq.load_table_from_json(
        [verified[text] for text in sorted(expected)], destination,
        job_config=job_config, location=bq.location)
    job.result()
    if set(get_compact(bq, destination, expected)) != expected:
        raise RuntimeError("Published compact table did not pass coverage verification.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true", help="Read-only coverage check")
    modes.add_argument("--apply", action="store_true", help="Generate missing vectors; publish compact table")
    args = parser.parse_args()
    project, _ = config()
    if os.getenv("EMBEDDING_MODEL", MODEL) != MODEL:
        raise ValueError(f"Use EMBEDDING_MODEL={MODEL} to match the existing RAG model.")
    vertex_location = os.getenv("VERTEX_LOCATION") or os.getenv("GOOGLE_CLOUD_LOCATION") or "global"
    bq = new_client()
    try:
        marts = bq.get_dataset(f"{project}.fd_marts")
        if marts.location.lower() != bq.location.lower():
            raise RuntimeError("fd_marts and fd_ai must be in the same BigQuery location.")
        destination = f"{project}.{DESTINATION}"
        expected = get_expected(bq, project)
        existing = get_compact(bq, destination, expected)
        legacy = get_legacy(bq, project, expected)
        metadata = {"project": project, "model": MODEL, "dimensions": DIMENSIONS, "task_type": TASK_TYPE}
        checkpoint = ROOT / "out" / f"review_text_embeddings_{project}.json"
        local = load_checkpoint(checkpoint, metadata, expected)
        rows = merge_rows(existing, legacy, local)
        missing = sorted(expected - rows.keys())
        print(f"Distinct review texts: {len(expected)}")
        print(f"Existing compact coverage: {len(existing)}")
        print(f"Legacy distinct-text coverage: {len(legacy)}")
        print(f"Local checkpoint coverage: {len(local)}")
        print(f"Reusable vectors: {len(rows)}; model calls needed: {len(missing)}", flush=True)
        if not args.apply:
            return
        if set(existing) == expected:
            print(f"Already complete: {destination}. No writes or model calls.")
            return
        save_checkpoint(checkpoint, metadata, rows)
        if missing:
            from google import genai
            ai = genai.Client(vertexai=True, project=project, location=vertex_location)
            try:
                for index, text in enumerate(missing, 1):
                    vector = generate_vector(ai, text)
                    rows[text] = make_row(text, vector, datetime.now(timezone.utc), "generated")
                    save_checkpoint(checkpoint, metadata, rows)
                    if index == 1 or index % 10 == 0 or index == len(missing):
                        print(f"Generated {index}/{len(missing)} missing vectors; total {len(rows)}/{len(expected)}", flush=True)
            finally:
                ai.close()
        publish(bq, destination, rows, expected)
        print(f"Verified {len(expected)} complete distinct-text vectors in {destination}.")
        print("Original review_embeddings, review_tags and review_text_tags were not modified.")
    finally:
        bq.close()


if __name__ == "__main__":
    main()
