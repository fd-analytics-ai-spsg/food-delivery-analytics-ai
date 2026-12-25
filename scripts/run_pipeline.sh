#!/usr/bin/env bash
# Rerun the whole pipeline: load, dbt, Gemini tagging, NLP scoring, AI tables.
set -eo pipefail
cd "$(dirname "$0")/.."


echo "1/5 Load the raw files"
bash scripts/load_raw.sh


echo "2/5 dbt: staging, main and summary tables, tests"
source dbt/.venv/bin/activate
(cd dbt/food_delivery && dbt build --exclude tag:ai)
deactivate


echo "3/5 Gemini: tag new reviews"
source .venv-ai/bin/activate
python src/tag_reviews.py --limit 1000000


echo "4/5 NLP model: score all reviews"
python src/ai/score_reviews.py
deactivate


echo "5/5 dbt: AI tables and tests"
source dbt/.venv/bin/activate
(cd dbt/food_delivery && dbt build --select tag:ai)
echo "Pipeline finished"