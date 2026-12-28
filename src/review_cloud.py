"""Shared helpers for the review pipeline only; no app or dbt changes."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROJECT = "fd-analytics-ai-spsg26"


def config():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    project = os.getenv("GOOGLE_CLOUD_PROJECT", DEFAULT_PROJECT)
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project):
        raise ValueError("Invalid Google Cloud project ID")
    return project, os.getenv("BQ_LOCATION")


def verify_datasets(client):
    project, configured = config()
    staging = client.get_dataset(f"{project}.fd_staging")
    ai = client.get_dataset(f"{project}.fd_ai")
    if staging.location.lower() != ai.location.lower():
        raise RuntimeError("fd_staging and fd_ai must be in the same BigQuery location.")
    if configured and configured.lower() != ai.location.lower():
        raise RuntimeError(f"BQ_LOCATION={configured} but fd_ai is in {ai.location}.")
    return ai.location


def new_client():
    from google.cloud import bigquery
    project, _ = config()
    discover = bigquery.Client(project=project)
    location = verify_datasets(discover)
    discover.close()
    return bigquery.Client(project=project, location=location)


def run_sql(client, filename):
    project, _ = config()
    sql = (ROOT / "sql" / "review_classification" / filename).read_text(encoding="utf-8")
    job = client.query(sql.replace(DEFAULT_PROJECT, project), location=client.location)
    return [dict(row.items()) for row in job.result()]
