# FD Analytics & AI Capstone

End-to-end data pipeline, BigQuery warehouse (`fd_raw`, `fd_staging`, `fd_marts`, `fd_ai`), and Vertex AI (Gemini) analytics platform built on Google Cloud (`asia-south1`).

## Repository Structure
- `src/` — Application and data ingestion pipeline code
- `sql/` — BigQuery DDL, transformations, and `fd_ai` model queries
- `notebooks/` — Exploratory analysis and Vertex AI prototyping
- `docs/` — Architecture diagrams and capstone documentation

## Team Guidelines
- Never commit `.env` files, service account JSON keys, or raw datasets.
- All changes to `main` must go through a feature branch and Pull Request.


## One - Time Project Setup  
SA=SA_APP

P=fd-analytics-ai-spsg26


# 1) Where the website's package is stored (once)
gcloud artifacts repositories create fd-apps \
  --repository-format=docker --location=asia-south1


# 2) Password in Secret Manager (once), readable only by the app account
printf 'CHOOSE_A_PASSWORD' | gcloud secrets create app-password --data-file=-
gcloud secrets add-iam-policy-binding app-password \
  --member="serviceAccount:$SA" --role="roles/secretmanager.secretAccessor"


# 3) The app account may run queries and call Gemini
gcloud projects add-iam-policy-binding $P \
  --member="serviceAccount:$SA" --role="roles/bigquery.jobUser"
gcloud projects add-iam-policy-binding $P \
  --member="serviceAccount:$SA" --role="roles/aiplatform.user"


# 4) Build the package (rerun with v2, v3... after each change)
gcloud builds submit app \
  --tag asia-south1-docker.pkg.dev/$P/fd-apps/fd-web:v1


# 5) Deploy
gcloud run deploy fd-web \
  --image=asia-south1-docker.pkg.dev/$P/fd-apps/fd-web:v1 \
  --region=asia-south1 \
  --service-account=$SA \
  --set-secrets=APP_PASSWORD=app-password:latest \
  --set-env-vars=GCP_PROJECT=$P,GCP_LOCATION=asia-south1 \
  --min-instances=0 --max-instances=3 --memory=1Gi \
  --session-affinity --allow-unauthenticated
## Review classification and evaluation (Phil)

Follow [docs/REVIEW_CLASSIFICATION.md](docs/REVIEW_CLASSIFICATION.md) for the revised 294-unique-text Gemini workflow, hand label upload, BigQuery accuracy and macro F1 evaluation. Use `python run_capstone.py --help` for the dedicated runner.

## Review insights and Ask integration

See [docs/ASK_PHASE_2.md](docs/ASK_PHASE_2.md) for the review mart build, Ask application validation, tracker reconciliation and evaluation instructions.
