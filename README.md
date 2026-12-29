# Food Delivery Analytics & AI Platform

End-to-end data warehouse, dbt transformation pipeline, Vertex AI (Gemini + embeddings + scikit-learn NLP), and Streamlit analytics web app built on Google Cloud (`asia-south1`) for the TalentSprint Work-Study Program Capstone.

- **Live Website:** https://fd-web-530666705526.asia-south1.run.app/ *(password-protected via Secret Manager; get your exact URL with `gcloud run services describe fd-web --region=asia-south1 --format="value(status.url)"`)*

> [!NOTE]
> **Simulated Data Notice:** All order transactions (10M orders), customer profiles (100K users), and customer reviews (300K reviews across 294 distinct texts) are **simulated data**. Restaurant and menu listings are sourced from static Swiggy catalog data.

---

## Database & Platform Architecture

```text
+-----------------------------------+
|       Google Cloud Storage        |
| gs://fd-analytics-ai-spsg-data/   |
|             fd_raw/               |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
|          fd_raw (Bronze)          |
|  7 raw text tables: orders,       |
|  order_items, reviews, users,     |
|  restaurants, menu, food          |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
|        fd_staging (Silver)        |
|  7 cleaned dbt views: stg_orders, |
|  stg_order_items, stg_reviews,    |
|  stg_users, stg_restaurants,      |
|  stg_menu_items, stg_food         |
+--------+-----------------+--------+
         |                 |
         v                 v
+----------------+  +---------------+
| fd_marts (Gold)|  | fd_ai (AI/ML) |
| - fct_orders   |  | - review_tags |
| - dim_users    |  | - review_     |
| - dim_restaur. |  |   embeddings  |
| - dim_menu_it. |  | - nlp_        |
| - dim_date     |  |   predictions |
| - mart_* (7)   |  | - hand_labels |
+--------+-------+  +-------+-------+
         |                  |
         +--------+---------+
                  |
                  v
+-----------------------------------+
|   Streamlit Web App (Cloud Run)   |
|   fd-web: Dashboard + Ask AI      |
|   (Router, Text-to-SQL, RAG)      |
+-----------------------------------+
```

### BigQuery Datasets & Key Tables

| Dataset | Layer | Tables / Views | Purpose |
| :--- | :--- | :--- | :--- |
| `fd_raw` | Bronze | `orders`, `order_items`, `reviews`, `users`, `restaurants`, `menu`, `food` | Raw CSVs stored as text so loads never fail |
| `fd_staging` | Silver | `stg_orders`, `stg_order_items`, `stg_reviews`, `stg_users`, `stg_restaurants`, `stg_menu_items`, `stg_food` | Type-cast, deduplicated, and cleaned dbt views |
| `fd_marts` | Gold (Star Schema) | `fct_orders` (10M), `dim_users` (100K), `dim_restaurants` (148.5K), `dim_menu_items` (1.06M), `dim_date` (1,096 days) | Partitioned & clustered core warehouse tables |
| `fd_marts` | Gold (Summary Marts) | `mart_daily_gmv`, `mart_delivery_sla`, `mart_cancellations`, `mart_user_cohorts`, `mart_restaurant_monthly`, `mart_item_sales`, `mart_review_insights` | Pre-aggregated counts/sums powering Dashboard & Text-to-SQL |
| `fd_ai` | AI & ML | `review_tags`, `review_embeddings`, `nlp_predictions`, `hand_labels` | Gemini tags, 768-dim embeddings, TF-IDF + LR predictions, 294 hand labels |

---

## Results

### RQ1: Gemini vs. our NLP model (sentiment, 294 hand-labelled review texts)
| Measure | Gemini (gemini-3.8-flash) | TF-IDF + logistic regression |
|---|---|---|
| Accuracy | 99.7% (293 of 294) | 99.0% (291 of 294) |
| Macro-F1 | 99.8% | 88.4% |
| Neutral texts right (of 4) | 4 | 2 |
| Speed | 12 calls for the 294 texts | 41,977 reviews per second |

The gap is the 4 neutral texts. Gemini's topic tags matched ours on only 43.5% of texts, because most reviews mention two topics but each review gets one.

### RQ2: the Ask assistant (25 test questions, 6 safety tests)
- Right source (numbers, reviews or both): 25 of 25
- Correct answers: 13 of 25 (52%)
- Unsafe requests blocked: 6 of 6

### RQ3: do late deliveries get worse reviews?
Late deliveries got 20.3% negative reviews vs. 20.0% for on-time ones: no real difference, because the simulated reviews were generated separately from the orders.

### Key numbers (Jan 2024 – Jun 2026, simulated data)
GMV ₹4,418,169,887 (about ₹441.8 crore) from 9,150,122 delivered orders · average order value ₹482.85 · discount rate 8.76% · cancellation rate 6.0% · 90.6% delivered within 45 minutes (median 31 minutes)

### dbt lineage
![dbt lineage graph](docs/dbt_lineage.png)

## Repository Structure

- `app/` — Streamlit web app (`streamlit_app.py`, `dashboard.py`, `ask.py`), AI modules (`ai/router.py`, `ai/text_to_sql.py`, `ai/rag.py`), `Dockerfile`, and `requirements.txt`
- `dbt/food_delivery/` — dbt BigQuery project (staging views, marts, schema descriptions, and data quality tests)
- `src/` — Python AI & embedding scripts (`tag_reviews.py`, `create-review-embeddings`, `test_ai_models.py`)
- `scripts/` — Raw load and end-to-end pipeline scripts (`load_raw.sh`, `run_pipeline.sh`)
- `SQL/` — BigQuery raw table DDL (`raw_tables.sql`)
- `notebooks/` — Exploratory analysis and ML model training notebooks
- `docs/` — Project report, data dictionary, metric definitions, and evaluation results

---

## Execution Steps (Running the App)

### Option 1: Run Locally
1. **Create/activate a Python 3.11+ virtual environment and install app dependencies:**
   ```bash
   pip install -r app/requirements.txt
   ```
2. **Authenticate with Google Cloud Application Default Credentials:**
   ```bash
   gcloud auth application-default login
   gcloud config set project fd-analytics-ai-spsg26
   ```
3. **Set environment variables and launch Streamlit:**
   ```bash
   # Bash / Cloud Shell
   export GCP_PROJECT=fd-analytics-ai-spsg26
   export GCP_LOCATION=asia-south1
   export APP_PASSWORD="your-password"
   streamlit run app/streamlit_app.py
   ```
   ```powershell
   # PowerShell (Windows)
   $env:GCP_PROJECT = "fd-analytics-ai-spsg26"
   $env:GCP_LOCATION = "asia-south1"
   $env:APP_PASSWORD = "your-password"
   .venv\Scripts\streamlit.exe run app/streamlit_app.py
   ```

### Option 2: Build & Deploy to Cloud Run
Run from the repository root in Cloud Shell (`SA` = read-only app service account with `roles/bigquery.jobUser`, `roles/aiplatform.user`, `roles/secretmanager.secretAccessor` on `app-password`, and `roles/bigquery.dataViewer` on `fd_marts` and `fd_ai`):

```bash
export P=fd-analytics-ai-spsg26
export SA="YOUR_SA_APP_EMAIL"

# Build the container image (increment tag v1 -> v2, v3... on updates)
gcloud builds submit app \
  --tag asia-south1-docker.pkg.dev/$P/fd-apps/fd-web:v1

# Deploy to Cloud Run
gcloud run deploy fd-web \
  --image=asia-south1-docker.pkg.dev/$P/fd-apps/fd-web:v1 \
  --region=asia-south1 \
  --service-account=$SA \
  --set-secrets=APP_PASSWORD=app-password:latest \
  --set-env-vars=GCP_PROJECT=$P,GCP_LOCATION=asia-south1 \
  --min-instances=0 --max-instances=3 --memory=1Gi \
  --session-affinity --allow-unauthenticated
```

---

## Documentation

All project documentation is stored in [`docs/`](docs/):
- **[Final Project Report](docs/final_project_report.md)** — Full capstone report covering architecture, star schema, AI/ML results, and evaluation
- **[High Level Implementation Plan](docs/High%20Level%20Implementation%20Plan.pdf)** & **[Project Proposal](docs/Food%20Delivery%20Analytics%20&%20AI%20Platform%20-%20Proposal.pdf)**
- **[Dataset Guide](docs/Food%20Delivery%20Dataset%20Guide.pdf)**, **[Data Dictionary](docs/data_dictionary.md)**, **[Column Names](docs/column_names.md)**, & **[Metric Definitions](docs/metric_definitions.md)**
- **[Review Classification](docs/REVIEW_CLASSIFICATION.md)**, **[Review Evaluation Results](docs/REVIEW_EVALUATION_RESULTS.md)**, & **[Ask Phase 2](docs/ASK_PHASE_2.md)**
- **[Model Comparison](docs/MODEL_COMPARISON.md)**: our NLP model vs. Gemini on the 294 hand labels
- **[dbt Test Results](docs/dbt_test_results.txt)** & **[25 Test Questions Evaluation Suite](docs/ask_evaluation_suite.json)**

---

## Team Members

- **Sourav** — GCP setup, Cloud Run deployment, Ask page shell, pipeline orchestration, audit tests, documentation
- **Suchita** — BigQuery raw/staging/core marts (`fct_orders`, dimensions, GMV/SLA/cancellations/cohorts), metric definitions, dbt docs
- **Phil** — Vertex AI review tagging, review embeddings, RAG, Text-to-SQL safety layer, query router, restaurant/item marts
- **Gouri** — Dataset cleaning, Streamlit Dashboard & charts, TF-IDF + Logistic Regression NLP model, test suite & presentation slides

---

## Team Guidelines
- Never commit `.env` files, service account JSON keys, or raw datasets.
- All changes to `main` should go through a feature branch and Pull Request.
