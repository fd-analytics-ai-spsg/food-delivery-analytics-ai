# dbt project: food_delivery

This dbt project builds the BigQuery warehouse for the Food Delivery Analytics & AI Platform: the cleaned views and the tables the website reads. All data is simulated.

## Layers

| Folder | Builds | BigQuery dataset | Stored as |
|---|---|---|---|
| `models/staging/` | `stg_*`: one cleaned view per raw table | `fd_staging` | Views |
| `models/marts/` | `fct_orders`, `dim_*` and the `mart_*` summary tables | `fd_marts` | Tables |
| `models/marts/ai/` | Tables that need the AI results, e.g. `mart_review_insights` | `fd_marts` | Tables, tagged `ai` |

- **Sources** (`models/staging/_sources.yml`): `fd_raw`, the 7 raw tables loaded from Cloud Storage with every column as text, and `fd_ai` (`review_tags`, `nlp_predictions`).
- **`macros/generate_schema_name.sql`** makes dbt write to our own datasets (`fd_staging`, `fd_marts`) instead of dbt's default names.
- **`persist_docs`** (in `dbt_project.yml`) copies the table and column descriptions from `models/marts/_marts.yml` into BigQuery, where the Ask view's Text-to-SQL reads them.

## Setup (once, in Cloud Shell)

```bash
cd ~/food-delivery-analytics-ai
python3 -m venv dbt/.venv
source dbt/.venv/bin/activate
pip install dbt-core==1.12.7 dbt-bigquery==1.12.4
gcloud auth application-default login
```

Each person keeps their own connection settings in `~/.dbt/profiles.yml`, outside GitHub:

```yaml
food_delivery:
  target: dev
  outputs:
    dev:
      type: bigquery
      method: oauth
      project: fd-analytics-ai-spsg26
      dataset: fd_staging
      location: asia-south1
      threads: 4
      maximum_bytes_billed: 10000000000   # 10 GB limit per query
```

Check the connection with `dbt debug`. It should end with "All checks passed!".

## Build

```bash
cd ~/food-delivery-analytics-ai && source dbt/.venv/bin/activate && cd dbt/food_delivery
dbt build --exclude tag:ai    # staging views, main and summary tables, and their tests
dbt build --select tag:ai     # the AI tables, once fd_ai.review_tags and fd_ai.nlp_predictions exist
```

At hand-over (Dec 3, 2026), the first command passed all 33 checks: 7 views, 9 tables and 17 tests. While `models/marts/ai/` is empty, dbt shows two harmless warnings about `tag:ai` and `marts.ai`.

- One model: `dbt run --select fct_orders`
- A model and everything built from it: `dbt run --select stg_orders+`
- Documentation site and lineage graph: `dbt docs generate`, then `dbt docs serve --port 8080` (in Cloud Shell, open Web Preview on port 8080)

## Models

| Model | One row is | Rows |
|---|---|---|
| `stg_orders` | One order | 10,000,000 |
| `stg_order_items` | One line in an order | 22,998,179 |
| `stg_reviews` | One review | 300,000 |
| `stg_users` | One customer | 100,000 |
| `stg_restaurants` | One restaurant | 148,541 |
| `stg_food` | One dish | 371,561 |
| `stg_menu_items` | One dish on one restaurant's menu | 1,060,214 |
| `fct_orders` | One order (partitioned by month, clustered by city, status and restaurant) | 10,000,000 |
| `dim_users` | One customer | 100,000 |
| `dim_restaurants` | One restaurant | 148,541 |
| `dim_menu_items` | One dish on a menu | 1,060,214 |
| `dim_date` | One day, 2024-01-01 to 2026-12-31 | 1,096 |
| `mart_daily_gmv` | Day × city × main cuisine | 2,370,012 |
| `mart_delivery_sla` | Day × city | 419,529 |
| `mart_cancellations` | Day × city × hour | 2,316,182 |
| `mart_user_cohorts` | Cohort month × months since first order | 464 |
| `mart_restaurant_monthly`, `mart_item_sales`, `mart_review_insights` | See the data dictionary | |

Every column is described in [docs/data_dictionary.md](../../docs/data_dictionary.md).

## Tests

- **`models/staging/_staging.yml`:** unique, not-null and allowed-value tests on the 7 views (16 tests).
- **`tests/assert_no_failed_conversions_orders.sql`:** checks that no order value was lost when converting text to numbers.
- **`models/marts/_marts.yml`:** the descriptions of the marts tables, and the tests on them (Gouri).
- **Audit tests (Sourav):** order totals add up, items match orders, every dish exists, every review has an order, delivery times are valid (Implementation Plan 2.6).
- **`tests/conftest.py` and `tests/test_sql_guard.py`:** Phil's Python tests for the Ask view's SQL safety check, run with pytest. dbt ignores them.

## Conventions

- **Names:** `stg_` for staging views, `fct_` for facts, `dim_` for dimensions, `mart_` for summary tables.
- **Staging is views; marts are tables.**
- **Summary tables store counts and sums,** and every rate is worked out from the sums. The rules are in [docs/metric_definitions.md](../../docs/metric_definitions.md); the cleaning rules are in [docs/column_names.md](../../docs/column_names.md).
- **Every change goes through a branch and a pull request.**

## Owners

Suchita: staging, `fct_orders`, the dims, the sales, delivery, cancellation and cohort tables, and the descriptions. Phil: the restaurant, dish and review insights tables. Gouri: tests on the marts and the docs site. Sourav: audit tests and the pipeline.
