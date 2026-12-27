
import os
import re
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.cloud import bigquery

load_dotenv()

# Configuration
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT", "fd-analytics-ai-spsg26")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "asia-south1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

# Only allow queries against these datasets.
ALLOWED_DATASETS = {
    item.strip()
    for item in os.getenv(
        "AI_ALLOWED_DATASETS",
        "fd_marts,fd_staging"
    ).split(",")
    if item.strip()
}

MAX_BYTES_BILLED = 1_000_000_000

if not PROJECT_ID:
    raise ValueError("GOOGLE_CLOUD_PROJECT is missing from .env")

bq_client = bigquery.Client(project=PROJECT_ID)

gemini_client = genai.Client(
    vertexai=True,
    project=PROJECT_ID,
    location=LOCATION
)


def get_database_schema():
    """Retrieve available tables and columns from BigQuery."""

    schema_description = []

    for dataset in sorted(ALLOWED_DATASETS):

        query = f"""
            SELECT
                table_name,
                column_name,
                data_type
            FROM `{PROJECT_ID}.{dataset}.INFORMATION_SCHEMA.COLUMNS`
            ORDER BY table_name, ordinal_position
        """

        rows = bq_client.query(query).result()

        for row in rows:
            schema_description.append(
                f"Table: `{PROJECT_ID}.{dataset}.{row.table_name}`\n"
                f"Column: {row.column_name} ({row.data_type})"
            )

    if not schema_description:
        raise ValueError(
            "No tables found in the approved datasets."
        )

    return "\n".join(schema_description)


def generate_sql(question):
    """Generate SQL using Gemini and actual database schemas."""

    schema = get_database_schema()

    prompt = f"""
You are an expert BigQuery SQL developer.

Convert the user's natural-language question into a valid
Google BigQuery SQL query.

AVAILABLE DATABASE SCHEMA:
{schema}

STRICT RULES:
1. Generate only a single SELECT query.
2. Do not generate INSERT, UPDATE, DELETE, MERGE,
   DROP, CREATE, ALTER, TRUNCATE, or other modifications.
3. Do not use stored procedures or scripting.
4. Only query tables listed in the supplied schema.
5. Always use fully qualified table names:
   `project.dataset.table`
6. Only use the approved datasets:
   {", ".join(sorted(ALLOWED_DATASETS))}
7. Do not invent table or column names.
8. Do not use SELECT *.
9. Use reasonable LIMIT values when appropriate.
10. Return only SQL. No Markdown or explanations.

USER QUESTION:
{question}
"""

    response = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0
        )
    )

    if not response.text:
        raise ValueError("Gemini did not return a SQL query.")

    sql = response.text.strip()

    # Remove Markdown code fences if Gemini adds them.
    sql = re.sub(
        r"^```(?:sql)?\s*|\s*```$",
        "",
        sql,
        flags=re.IGNORECASE
    ).strip()

    return sql


def validate_sql(sql):
    """Validate generated SQL before execution."""

    sql = sql.strip()

    if not sql:
        raise ValueError("SQL query is empty.")

    # Only a single SELECT statement is allowed.
    if not re.match(r"^SELECT\b", sql, re.IGNORECASE):
        raise ValueError("Only SELECT queries are allowed.")

    # Block multiple statements.
    if ";" in sql:
        raise ValueError("Multiple SQL statements are not allowed.")

    # Block SQL comments.
    if "--" in sql or "/*" in sql or "*/" in sql:
        raise ValueError("SQL comments are not allowed.")

    forbidden_keywords = [
        "INSERT", "UPDATE", "DELETE", "MERGE",
        "DROP", "CREATE", "ALTER", "TRUNCATE",
        "GRANT", "REVOKE", "CALL", "EXECUTE",
        "EXPORT", "LOAD", "ASSERT"
    ]

    for keyword in forbidden_keywords:
        pattern = rf"\b{keyword}\b"

        if re.search(pattern, sql, re.IGNORECASE):
            raise ValueError(
                f"Forbidden SQL operation detected: {keyword}"
            )

    # Require fully qualified, backtick-quoted table names.
    table_references = re.findall(
        r"\b(?:FROM|JOIN)\s+`([^`]+)`",
        sql,
        flags=re.IGNORECASE
    )

    if not table_references:
        raise ValueError(
            "Query must reference an approved BigQuery table."
        )

    # Reject unquoted or unqualified table references.
    unquoted_reference = re.search(
        r"\b(?:FROM|JOIN)\s+(?!`)",
        sql,
        flags=re.IGNORECASE
    )

    if unquoted_reference:
        raise ValueError(
            "All table references must be fully qualified "
            "and enclosed in backticks."
        )

    for reference in table_references:

        parts = reference.split(".")

        if len(parts) != 3:
            raise ValueError(
                f"Invalid table reference: {reference}"
            )

        project, dataset, table = parts

        if project != PROJECT_ID:
            raise ValueError(
                "Queries against other projects are not allowed."
            )

        if dataset not in ALLOWED_DATASETS:
            raise ValueError(
                f"Dataset {dataset} is not approved."
            )

        if not table:
            raise ValueError("Invalid table name.")

    return True


def execute_query(sql):
    """Dry-run and execute a validated query."""

    validate_sql(sql)

    # First perform a dry run to check SQL and estimate bytes.
    dry_run_config = bigquery.QueryJobConfig(
        dry_run=True,
        use_query_cache=False
    )

    dry_run_job = bq_client.query(
        sql,
        job_config=dry_run_config
    )

    estimated_bytes = dry_run_job.total_bytes_processed or 0

    if estimated_bytes > MAX_BYTES_BILLED:
        raise ValueError(
            "Query exceeds the configured data processing limit."
        )

    # Execute the actual query with a processing limit.
    query_config = bigquery.QueryJobConfig(
        maximum_bytes_billed=MAX_BYTES_BILLED,
        use_query_cache=True
    )

    query_job = bq_client.query(
        sql,
        job_config=query_config
    )

    rows = query_job.result()

    results = [
        dict(row.items())
        for row in rows
    ]

    return results


def answer_data_question(question):
    """Complete Text-to-SQL pipeline."""

    sql = generate_sql(question)

    validate_sql(sql)

    results = execute_query(sql)

    return {
        "method": "TEXT_TO_SQL",
        "question": question,
        "sql": sql,
        "results": results
    }

def answer_numbers(question):
    """Answer numerical business questions using BigQuery."""

    result = answer_data_question(question)

    result["method"] = "ANSWER_NUMBERS"

    return result


if __name__ == "__main__":

    question = input("Ask a question about your data: ")

    try:
        result = answer_data_question(question)

        print("\nGENERATED SQL:")
        print(result["sql"])

        print("\nQUERY RESULTS:")

        for row in result["results"]:
            print(row)

    except Exception as error:
        print(f"\nError: {error}")
