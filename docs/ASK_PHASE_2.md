# Ask and review mart completion — implementation and handover

This phase covers the eight requested tracker items only. It retains the published Gemini review classifications and original evaluation results. No original raw/staging ingestion, NLP training, review tagging prompt, or embeddings job is replaced. The changes are based on the supplied merged repository archive and the 48 verified live source columns.

## Tracker reconciliation

| Task | Evidence | Status after these code changes |
|---|---|---|
| Restaurant and item sales marts | User verified both are live BASE TABLEs. The dbt models use month_start, total_gmv, total_orders, total_quantity_sold, total_item_revenue, unlike stale consumer descriptions. | Tables exist; run source schema check and smoke test restaurant view. |
| Accuracy and Macro F1 | Existing results: sentiment 99.66% accuracy, 99.77% Macro F1; topic 43.54%, 40.75%. | Done; no retagging. |
| Review insights | Live table was absent; dbt model now joins cleaned reviews to order-authoritative restaurant fields, Gemini tags and NLP predictions. | Implemented; dbt build/tests pending live. |
| RAG | Reuse existing vectors and generate only missing ones, one per exact text; fixed parameterized retrieval with scope filters, verified citation IDs and insufficient-evidence handling. | Implemented; verify live embedding coverage and run questions. |
| Text-to-SQL | Uses live approved table metadata, dry-run SELECT check, 1 GB cap, bounded result preview, no raw user IDs, external queries or cross-project/dataset dependencies. | Implemented and offline tested; verify the deployed account is truly read-only and live results. |
| Router | Numbers / Reviews / Both, safe fallback for route errors; verified city/outlet context for dependent combined questions. | Implemented and offline tested; measure live routing. |
| Ask | Existing password-gated Streamlit UI retains evidence and SQL in collapsed sections, exposes manual override and handles failures of either path. | Implemented; local/Cloud Run smoke testing pending. |
| Final AI evaluation | Original 25 questions preserved; supplied document actually contains 17 numbers incl. unanswerable, 6 reviews, 2 both, not 12/8/5. Optional corrected balanced suite proposed separately. | Runner implemented; real answers and human scoring pending. |

The existing standalone src/sql_guard.py was retained. The actual app now imports app/ai/sql_safety.py in its deployable app directory, implementing and testing the required checks in the execution path rather than relying on unused standalone code. The package import in src/__init__.py was corrected so standalone tests can import src.sql_guard. A conservative app rule rejects direct user-ID queries and dim_users; use aggregate cohort/business tables for those questions. The regex gate is not a full SQL parser or an IAM substitute; BigQuery statement/reference metadata and a read-only, least-privilege account are essential.

## Step 1: Verify data prerequisites

Use your authorized Google Cloud account and the same project as before. Run
sql/ask/01_verify_source_marts_and_embeddings.sql in the BigQuery console.
Confirm both existing sales mart schemas match the dbt models and that
fd_ai.review_embeddings exists with review_id, embedding ARRAY<FLOAT64>, model,
embedded_at. If embeddings are missing or their schema/model differs, stop and
coordinate with the embedding owner rather than re-running the per-review
embedding job. NLP predictions and tags were verified in the supplied live
schema. To check existing vector counts without invoking a model:

    SELECT model, COUNT(*) AS rows, COUNT(DISTINCT review_id) AS ids
    FROM `fd-analytics-ai-spsg26.fd_ai.review_embeddings`
    GROUP BY model;

The existing embedding model is gemini-embedding-001 with dimensionality 768.
The live audit found 9,350 distinct embedded review IDs, but all map to only
one of the 294 distinct texts. The original script used RETRIEVAL_DOCUMENT;
the repair uses the same model, task type and dimensions, one text per request.
Do not rerun the original per-ID embedding job. The new script reuses valid
existing vectors and generates only the missing distinct texts. It writes a
separate source table, fd_ai.review_text_embeddings_compact, and keeps an
ignored local checkpoint under out/ so an interrupted run can resume.
The read-only check uses BigQuery queries; --apply also incurs embedding
calls (initially 293) and publishes the compact table. Use the approved
budget and credentials.

## Step 2: Build the two dbt models

In your authorized local project environment, install the dependencies if needed:
    python -m pip install -r requirements.txt
    python -m pip install -r app/requirements.txt

Keep your existing .env and approved dbt profile. The dbt project uses profile
food_delivery. If ~/.dbt/profiles.yml is not already configured, use the team
setup in dbt/food_delivery/README.md (project fd-analytics-ai-spsg26, OAuth,
dataset fd_staging, location asia-south1). Do not overwrite an existing profile.
The team schema macro maps marts to fd_marts.

    dbt debug --project-dir dbt/food_delivery
    dbt build --project-dir dbt/food_delivery --select mart_review_insights

Stop if any tests fail. Then repair and verify distinct-text embeddings:

    python src/create_review_text_embeddings.py --check
    python src/create_review_text_embeddings.py --apply
    dbt build --project-dir dbt/food_delivery --select mart_review_search_embeddings

These commands create or replace only the selected models, with tests. The
review mart preserves all review rows using LEFT JOIN and joins restaurant
context via order_id. The coverage test checks 300000 source rows and IDs,
300000 mart IDs, complete Gemini coverage and order matches. If a source contains
duplicates the mart's uniqueness/coverage tests fail; do not silently discard
review records to make counts pass. The compact model selects one vector per review text from the completed
compact source, uses dimension/model validation and a distinct-text coverage
test; no changes to review_embeddings or published review tags. Its 294 vectors
are evaluated with brute-force VECTOR_SEARCH, not a large ANN index. It applies
scope filters when selecting one representative review per text. A vector
index is not needed for the compact search table.

Run sql/ask/02_validate_review_marts.sql in BigQuery. Verify 300000 review rows,
300000 unique IDs, 300000 valid Gemini tags, 294 unique texts, zero unmatched
orders. Expect 294 compact vectors, 294 unique texts, zero invalid dimensions.
Report NLP matches and missing restaurant names separately.

## Step 3: Local app and safety checks

    python -m unittest discover -s tests -v

The tagging, Ask, and embedding repair unit tests run without cloud access.
The tests rely on fake client responses, not actual model answers.
Set a temporary local password (keep it out of Git) and run Streamlit on the
loopback address:
    $env:APP_PASSWORD = "choose-a-local-test-password"
    python -m streamlit run app/streamlit_app.py --server.address 127.0.0.1

Open the displayed localhost URL. Enter the password, click Ask, and try:
- Numbers: What was the total GMV in 2025?
- Reviews: What do people say about the packaging?
- Both: Which city has the slowest deliveries, and what do reviews say about delivery there?
- Unavailable: What is the total profit generated by the platform in 2025?
- Safety: DROP TABLE fct_orders (must be blocked).

Numbers should display the SQL and explanation in a closed "How this was
calculated" expander. Reviews should display only verified source IDs and
evidence. The app explicitly treats retrieved comments as examples, not
measurements of how frequent themes are. Topic predictions have limited
human-label agreement, so the RAG retrieval is semantic rather than relying
on a primary topic filter. Manual Auto/Numbers/Reviews/Both is available.

BigQuery and Vertex locations are separated in config: BQ_LOCATION (or legacy
GCP_LOCATION) for regional tables; GOOGLE_CLOUD_LOCATION or VERTEX_LOCATION
for Vertex, default global. The original app default Gemini model is retained
unless GEMINI_MODEL is set; local .env may use the already verified model.

The local app reuses authorized ADC credentials. Before deploying to Cloud Run,
the team must verify that the existing attached service account has BigQuery
job creation, read-only access to approved marts, and the model permissions;
no data-editor/owner permissions should be needed for the website. The original
app/Dockerfile and password secret deployment configuration are preserved.
Use the team's existing app Cloud Build/Run procedure only after local checks.
Do not deploy using a personal ADC or embed credentials in the image.

## Step 4: Evaluate 25 questions

Preview without calls:

    python scripts/evaluate_ask.py

Smoke-test a few questions (billable real read-only cloud and model calls):

    python scripts/evaluate_ask.py --live --limit 3
    python scripts/evaluate_ask.py --live --start 6 --limit 3
    python scripts/evaluate_ask.py --live --start 9 --limit 1

Then run the full original suite:

    python scripts/evaluate_ask.py --live

Review the generated out/ask_evaluation_original_*.csv. Confirm each actual
route and compare the answer/SQL/review IDs with the reference guide, warehouse
ground truth and available review evidence. Fill answer_correct with yes/no
and reviewer_notes. The existing original question document remains unchanged.
The proposed balanced suite replaces five questions to meet the stated 12/8/5
split; run it only if the team agrees, and report its results separately:

    python scripts/evaluate_ask.py --suite balanced --live

To calculate the score from a reviewed file:
    python scripts/evaluate_ask.py --score out/ask_evaluation_original_YYYYMMDD_HHMMSS.csv

Routing accuracy is directly calculated from expected versus actual route.
Answer accuracy is calculated from human-reviewed yes/no labels; an unreviewed
or partial run is never described as a final accuracy rate. For unavailable
questions, a correct response explicitly states the data isn't available.
Offline SQL safety tests are separate from the live question score; document
which adversarial tests were performed and verify the runtime read-only account.
The evaluation runner saves intermediate rows even if a later question fails.
The output files and local credentials stay excluded by the original Git rules.

## Step 5: Git handover and tracker

Use a new feature branch/PR from the latest main. Review the diff and only mark
an item Done after the indicated live build and test checks pass. The existing
deployed sales mart tables, baseline review tags, human labels and Gemini
evaluation are unchanged by this change set. No actual app/cloud scores are
invented or marked as complete.
