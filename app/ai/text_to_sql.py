import os
import re

from dotenv import load_dotenv
from google import genai
from google.cloud import bigquery
from google.genai import types
from pydantic import BaseModel

load_dotenv()

# Configuration
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")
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

BLOCKED = re.compile(
    r"\b(insert|update|delete|merge|drop|create|alter|truncate|grant|"
    r"revoke|call|execute|export|load|assert)\b",
    re.IGNORECASE,
)
OTHER_DATASETS = re.compile(
    r"\b(fd_raw|fd_staging|information_schema)\b",
    re.IGNORECASE,
)

SCHEMA_TEXT = """
fct_orders(order_id, order_date, order_hour, user_id, restaurant_id, area, city,
  main_cuisine, payment_method, order_status, is_delivered, items_count,
  sales_qty, subtotal, discount, delivery_fee, gst, sales_amount,
  customer_rating, delivery_time_min, is_on_time)
mart_daily_gmv(order_date, city, main_cuisine, orders, delivered_orders,
  gmv, net_food_sales, items_sold, aov, discount, subtotal)
mart_delivery_sla(order_date, city, delivered_orders, median_delivery_min,
  p90_delivery_min, on_time_orders, on_time_rate)
mart_cancellations(order_date, city, order_hour, orders, cancelled_orders,
  refunded_orders, cancellation_rate, refund_rate)
mart_user_cohorts(cohort_month, months_since_first, active_users,
  cohort_users, retention_rate)
dim_restaurants(restaurant_id, restaurant_name, area, city, rating, cost_for_two,
  main_cuisine)
dim_users(user_id, age, age_group, gender, marital_status, occupation,
  monthly_income, education, family_size)
mart_restaurant_monthly(restaurant_id, order_month, restaurant_name, area, city,
  main_cuisine, orders, delivered_orders, cancelled_orders, gmv,
  delivery_minutes, on_time_orders, rating_sum, rated_orders)
mart_item_sales(restaurant_id, food_id, restaurant_name, area, city, food_name,
  is_veg, orders, units_sold, item_sales)
mart_review_insights(review_id, review_date, restaurant_id, restaurant_name,
  city, main_cuisine, rating, review_text, sentiment, topic, is_tagged,
  delivery_time_min, is_on_time)
Rules: money is INR. GMV = SUM(sales_amount) of delivered orders.
order_status is 'delivered', 'cancelled' or 'refunded'.
To combine rows, never average aov or rates: recompute from the sums.
Restaurant names repeat across outlets (chains): when a name matches several
outlets, group by restaurant_name, area and city.
Per restaurant: aov = gmv / delivered_orders, average delivery time =
delivery_minutes / delivered_orders, average rating = rating_sum / rated_orders.
item_sales is before order discounts; use units_sold for top-selling dishes.
Review topics: food quality, delivery, pricing, service, packaging, other.
Reviews never mention dishes, cleanliness or hygiene.
Discount rate = SUM(discount) / SUM(subtotal), from mart_daily_gmv.
dim_users joins fct_orders on user_id. Only show totals or averages by group,
never rows about individual users.
"""

PROMPT = """You write ONE BigQuery Standard SQL SELECT query that answers
the question. Use only the tables below (dataset fd_marts, no dataset
prefix needed). Add LIMIT 100 unless the question asks for a single total.
Also write one plain-English sentence for users saying what was counted, with
no SQL words (for example: 'Delivered orders in Hyderabad, Jan-Mar 2026, from
the daily sales table').

{schema}
Question: {question}"""


class SqlAnswer(BaseModel):
    sql: str
    explanation: str


def _get_clients(bq=None, ai=None):
    if bq is None:
        bq = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    if ai is None:
        ai = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)
    return bq, ai


def generate_sql(question, ai=None):
    """Generate a single BigQuery SELECT query and plain-English explanation."""
    _, ai = _get_clients(ai=ai)
    response = ai.models.generate_content(
        model=GEMINI_MODEL,
        contents=PROMPT.format(schema=SCHEMA_TEXT, question=question),
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=SqlAnswer,
        ),
    )
    if response.parsed is None:
        raise ValueError("Gemini did not return a SQL query.")
    sql = response.parsed.sql.strip().rstrip(";")
    return sql, response.parsed.explanation.strip()


def validate_sql(sql):
    """Raise ValueError if the query is not allowed."""
    if not sql or not sql.strip():
        raise ValueError("SQL query is empty.")
    lowered = sql.lower().lstrip("( \n\t")
    if not lowered.startswith(("select", "with")):
        raise ValueError("Only SELECT queries are allowed.")
    if ";" in sql:
        raise ValueError("Only one statement is allowed.")
    if "--" in sql or "/*" in sql or "*/" in sql:
        raise ValueError("SQL comments are not allowed.")
    if BLOCKED.search(sql):
        raise ValueError("The query contains a blocked keyword.")
    if OTHER_DATASETS.search(sql):
        raise ValueError("Only the fd_marts tables can be used.")
    return True


def run_sql(sql, bq=None):
    """Dry-run to check bytes, then execute against fd_marts."""
    bq, _ = _get_clients(bq=bq)
    validate_sql(sql)
    dataset = f"{PROJECT_ID}.fd_marts"
    dry = bq.query(
        sql,
        job_config=bigquery.QueryJobConfig(
            default_dataset=dataset,
            dry_run=True,
            use_query_cache=False,
        ),
    )
    estimated = dry.total_bytes_processed or 0
    if estimated > MAX_BYTES_BILLED:
        gb = estimated / 1e9
        raise ValueError(f"This query would read {gb:.1f} GB (limit 1 GB).")

    job = bq.query(
        sql,
        job_config=bigquery.QueryJobConfig(
            default_dataset=dataset,
            maximum_bytes_billed=MAX_BYTES_BILLED,
            use_query_cache=True,
        ),
    )
    return job.to_dataframe()


def answer_numbers(question, bq=None, ai=None):
    """Return (summary, explanation, sql, dataframe)."""
    bq, ai = _get_clients(bq, ai)
    sql, explanation = generate_sql(question, ai)
    validate_sql(sql)
    df = run_sql(sql, bq)
    summary_resp = ai.models.generate_content(
        model=GEMINI_MODEL,
        contents=(
            f"Question: {question}\nQuery result:\n"
            f"{df.head(20).to_csv(index=False)}\n"
            "Answer in one or two sentences using only this result."
        ),
    )
    summary = summary_resp.text or "Query completed."
    return summary, explanation, sql, df
