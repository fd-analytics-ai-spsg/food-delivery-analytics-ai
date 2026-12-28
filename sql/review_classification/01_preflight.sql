-- Run before calling Gemini. Use the BigQuery dataset location.
SELECT
  COUNT(*) AS total_reviews,
  COUNT(DISTINCT review_id) AS distinct_review_ids,
  COUNT(DISTINCT review_text) AS distinct_nonnull_texts,
  COUNTIF(review_text IS NULL OR TRIM(review_text) = '') AS missing_texts
FROM `fd-analytics-ai-spsg26.fd_staging.stg_reviews`;
-- Expected: 300000, 300000, 294, 0.
