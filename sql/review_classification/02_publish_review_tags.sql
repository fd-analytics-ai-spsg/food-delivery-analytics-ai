-- Step 5. Review the checks before authorizing table replacement.
ASSERT (
  SELECT COUNT(*) = 294
    AND COUNT(DISTINCT review_text) = 294
    AND COUNTIF(review_text IS NULL OR TRIM(review_text) = ''
      OR sentiment IS NULL OR sentiment NOT IN ('positive','neutral','negative')
      OR topic IS NULL OR topic NOT IN ('delivery','food quality','packaging','pricing','service','other')
      OR model IS NULL OR TRIM(model) = '' OR tagged_at IS NULL) = 0
  FROM `fd-analytics-ai-spsg26.fd_ai.review_text_tags`
) AS 'Expected 294 unique and complete predictions';

ASSERT (
  SELECT COUNT(*) = 300000 AND COUNT(DISTINCT review_id) = 300000
  FROM `fd-analytics-ai-spsg26.fd_staging.stg_reviews`
) AS 'Unexpected number of review IDs';

ASSERT (
  SELECT COUNTIF(t.review_text IS NULL) = 0
  FROM `fd-analytics-ai-spsg26.fd_staging.stg_reviews` r
  LEFT JOIN `fd-analytics-ai-spsg26.fd_ai.review_text_tags` t USING (review_text)
) AS 'Unmatched staging reviews: publish stopped';

CREATE OR REPLACE TABLE `fd-analytics-ai-spsg26.fd_ai.review_tags` AS
SELECT r.review_id, t.sentiment, t.topic, t.model, t.tagged_at
FROM `fd-analytics-ai-spsg26.fd_staging.stg_reviews` r
JOIN `fd-analytics-ai-spsg26.fd_ai.review_text_tags` t USING (review_text);

SELECT COUNT(*) AS row_count, COUNT(DISTINCT review_id) AS unique_review_ids
FROM `fd-analytics-ai-spsg26.fd_ai.review_tags`;
