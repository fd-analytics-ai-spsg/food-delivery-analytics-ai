#!/usr/bin/env bash
# Load the 7 CSV files from the bucket into fd_raw (overwrites each table).
set -euo pipefail
B=gs://fd-analytics-ai-spsg-data/fd_raw
FLAGS="--source_format=CSV --skip_leading_rows=1 --allow_quoted_newlines --replace"


# Generated files are clean: strict, any bad row stops the load
for t in orders order_items reviews; do
  bq --location=asia-south1 load $FLAGS fd_raw.$t $B/$t.csv
done


# Real files have some broken rows: allow short rows, skip up to 1,000 bad rows
LOOSE="--allow_jagged_rows --max_bad_records=1000"
bq --location=asia-south1 load $FLAGS $LOOSE fd_raw.restaurants $B/restaurant.csv
for t in food menu users; do    # users last, so a problem there can't stop food and menu
  bq --location=asia-south1 load $FLAGS $LOOSE fd_raw.$t $B/$t.csv
done