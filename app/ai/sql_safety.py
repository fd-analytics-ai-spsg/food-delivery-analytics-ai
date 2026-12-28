"""Fail-closed validation of model-generated BigQuery SQL in the deployed app.

BigQuery's dry-run parser and references are authoritative for query type/table
metadata. A narrow lexical gate rejects unsupported syntax/functions before dry
run. A genuinely read-only service account is still the essential IAM boundary.
"""
import re

from .config import PROJECT_ID, BQ_LOCATION, MAX_BYTES_BILLED

ALLOWED_TABLES = frozenset({
    "fct_orders", "dim_restaurants", "dim_date", "dim_menu_items",
    "mart_daily_gmv", "mart_delivery_sla", "mart_cancellations",
    "mart_user_cohorts", "mart_restaurant_monthly", "mart_item_sales",
    "mart_review_insights",
})
BLOCKED = re.compile(
    r"\b(insert|update|delete|merge|drop|create|alter|truncate|grant|revoke|"
    r"call|execute|export|load|assert|external_query|information_schema|"
    r"fd_raw|fd_staging|fd_ai|vector_search|ai\.search|remote|"
    r"user_id|dim_users|to_json|to_json_string|struct)\b", re.I
)
# No dataset-qualified UDFs, external or remote functions or ML model calls.
QUALIFIED_CALL = re.compile(r"(?:`[^`]+`|\b[\w-]+\.[\w.-]+)\s*\(", re.I)
STAR_SELECT = re.compile(
    r"\bselect\s+(?:(?:all|distinct|as\s+value)\s+)*(?:\w+\.)?\*|\b\w+\.\*|,\s*\*(?=\s*(?:,|from|except|replace|$))", re.I)


class UnsafeQueryError(ValueError):
    """A rejection; the query has not been executed."""


def validate_sql(sql):
    if not isinstance(sql, str) or not sql.strip():
        raise UnsafeQueryError("SQL query is empty.")
    sql = sql.strip()
    if not re.match(r"^(select|with)\b", sql, re.I):
        raise UnsafeQueryError("Only SELECT queries are allowed.")
    if any(token in sql for token in (";", "--", "/*", "*/")):
        raise UnsafeQueryError("Only one uncommented query is allowed.")
    if BLOCKED.search(sql) or QUALIFIED_CALL.search(sql):
        raise UnsafeQueryError("Unsupported dataset, user-level data, or SQL operation.")
    if STAR_SELECT.search(sql):
        raise UnsafeQueryError("Select explicit approved columns rather than SELECT *.")
    return True


def validate_result_schema(fields):
    # Explicit scalar projections only. Prevent displaying full user/order structs.
    for field in fields or ():
        if (field.name.lower() == "user_id" or field.field_type.upper() in ("RECORD", "STRUCT")):
            raise UnsafeQueryError("Raw user identifiers and structured records are not returned.")


def validate_dry_run(job, project=PROJECT_ID, max_bytes=MAX_BYTES_BILLED):
    if getattr(job, "statement_type", None) != "SELECT":
        raise UnsafeQueryError("BigQuery did not identify a SELECT statement.")
    estimated = getattr(job, "total_bytes_processed", None)
    if estimated is None or estimated < 0:
        raise UnsafeQueryError("BigQuery could not estimate the scan size.")
    if estimated > max_bytes:
        raise UnsafeQueryError(f"Query exceeds the 1 GB scan limit ({estimated:,} bytes).")
    tables = getattr(job, "referenced_tables", None)
    if not tables:
        raise UnsafeQueryError("No approved table reference was confirmed by the dry run.")
    for table in tables:
        if (table.project != project or table.dataset_id != "fd_marts"
                or table.table_id not in ALLOWED_TABLES):
            raise UnsafeQueryError("Query references a table outside the approved marts.")
    validate_result_schema(getattr(job, "schema", None))
    return estimated


def run_safe_query(client, sql, *, max_rows=100):
    import pandas as pd
    from google.cloud import bigquery
    validate_sql(sql)
    dataset = f"{PROJECT_ID}.fd_marts"
    try:
        dry = client.query(sql, location=BQ_LOCATION, job_config=bigquery.QueryJobConfig(
            default_dataset=dataset, dry_run=True, use_query_cache=False,
            use_legacy_sql=False))
    except Exception as exc:
        raise UnsafeQueryError("BigQuery dry run failed; the query was not executed.") from exc
    estimated = validate_dry_run(dry)
    job = client.query(sql, location=BQ_LOCATION, job_config=bigquery.QueryJobConfig(
        default_dataset=dataset, maximum_bytes_billed=MAX_BYTES_BILLED, use_legacy_sql=False))
    # Fetch only a bounded preview, not an unbounded DataFrame.
    result = job.result(max_results=max_rows + 1)
    validate_result_schema(result.schema)
    rows = [dict(row.items()) for row in result]
    cols = [f.name for f in result.schema]
    frame = pd.DataFrame(rows[:max_rows], columns=cols)
    frame.attrs["truncated"] = len(rows) > max_rows or (result.total_rows or 0) > max_rows
    frame.attrs["estimated_bytes"] = estimated
    frame.attrs["total_rows"] = result.total_rows
    return frame
