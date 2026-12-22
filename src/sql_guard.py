"""Safety layer for LLM-generated BigQuery SQL: SELECT only, max 1 GiB scanned."""
from dataclasses import dataclass

from google.cloud import bigquery

MAX_BYTES = 1024**3  # 1 GiB
LOCATION = "asia-south1"
# Reads as SELECT, but sends SQL to an external database that this check cannot see.
BLOCKED_KEYWORDS = ("EXTERNAL_QUERY",)


class UnsafeQueryError(Exception):
    """Raised when a query is rejected. It has not been executed."""


@dataclass
class CheckResult:
    sql: str
    estimated_bytes: int


def check_query(client: bigquery.Client, sql: str, max_bytes: int = MAX_BYTES) -> CheckResult:
    """Dry-run the SQL (free, nothing executes) and reject anything unsafe."""
    if not sql or not sql.strip():
        raise UnsafeQueryError("Empty query.")
    for word in BLOCKED_KEYWORDS:
        if word in sql.upper():
            raise UnsafeQueryError(f"{word} is not allowed.")

    config = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
    try:
        job = client.query(sql, job_config=config, location=LOCATION)
    except Exception as exc:  # fail closed: no successful dry run, no execution
        raise UnsafeQueryError(f"Dry run failed: {exc}") from exc

    # BigQuery's own parser decides the type. Multi-statement input is "SCRIPT".
    if job.statement_type != "SELECT":
        raise UnsafeQueryError(f"Only SELECT is allowed, got {job.statement_type}.")

    size = job.total_bytes_processed
    if size is None:
        raise UnsafeQueryError("Could not estimate query size.")
    if size > max_bytes:
        raise UnsafeQueryError(
            f"Query would scan {size / 1024**3:.2f} GiB; limit is {max_bytes / 1024**3:.2f} GiB."
        )
    return CheckResult(sql, size)


def run_safe_query(client: bigquery.Client, sql: str, max_bytes: int = MAX_BYTES):
    """Check, then execute. BigQuery also enforces the cap on the real job."""
    check_query(client, sql, max_bytes)
    config = bigquery.QueryJobConfig(maximum_bytes_billed=max_bytes)
    return client.query(sql, job_config=config, location=LOCATION).result()