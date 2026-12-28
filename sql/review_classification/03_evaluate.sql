-- Step 7. Evaluate 294 unique texts with equal weight.
-- The manual workbook uses comment, not review_text or review_id.
ASSERT (
  SELECT COUNT(*) = 294 AND COUNT(DISTINCT comment) = 294
    AND COUNTIF(comment IS NULL OR TRIM(comment) = ''
      OR sentiment IS NULL OR LOWER(TRIM(sentiment)) NOT IN ('positive','neutral','negative')
      OR topic IS NULL OR LOWER(TRIM(topic)) NOT IN ('delivery','food quality','packaging','pricing','service','other')) = 0
  FROM `fd-analytics-ai-spsg26.fd_ai.hand_labels`
) AS 'Invalid or incomplete hand labels';

ASSERT (
  SELECT COUNT(*) = 294 AND COUNT(DISTINCT review_text) = 294
    AND COUNTIF(review_text IS NULL
      OR sentiment IS NULL OR LOWER(TRIM(sentiment)) NOT IN ('positive','neutral','negative')
      OR topic IS NULL OR LOWER(TRIM(topic)) NOT IN ('delivery','food quality','packaging','pricing','service','other')) = 0
  FROM `fd-analytics-ai-spsg26.fd_ai.review_text_tags`
) AS 'Invalid or incomplete Gemini predictions';

CREATE TEMP TABLE matched AS
SELECT h.comment,
       LOWER(TRIM(h.sentiment)) AS actual_sentiment,
       LOWER(TRIM(t.sentiment)) AS predicted_sentiment,
       LOWER(TRIM(h.topic)) AS actual_topic,
       LOWER(TRIM(t.topic)) AS predicted_topic
FROM `fd-analytics-ai-spsg26.fd_ai.hand_labels` h
LEFT JOIN `fd-analytics-ai-spsg26.fd_ai.review_text_tags` t
ON h.comment = t.review_text;

ASSERT (
  SELECT COUNT(*) = 294
    AND COUNTIF(predicted_sentiment IS NULL OR predicted_topic IS NULL) = 0
  FROM matched
) AS 'All 294 hand labels must match a prediction exactly';

CREATE TEMP TABLE evaluated AS
SELECT 'sentiment' AS task, actual_sentiment AS actual, predicted_sentiment AS predicted FROM matched
UNION ALL
SELECT 'topic', actual_topic, predicted_topic FROM matched;

CREATE TEMP TABLE per_class AS
WITH classes AS (
  SELECT 'sentiment' AS task, label FROM UNNEST(['positive','neutral','negative']) AS label
  UNION ALL
  SELECT 'topic', label FROM UNNEST(['delivery','food quality','packaging','pricing','service','other']) AS label
), counts AS (
  SELECT c.task, c.label,
    COUNTIF(e.actual = c.label) AS support,
    COUNTIF(e.predicted = c.label) AS predicted_count,
    COUNTIF(e.actual = c.label AND e.predicted = c.label) AS tp,
    COUNTIF(e.actual != c.label AND e.predicted = c.label) AS fp,
    COUNTIF(e.actual = c.label AND e.predicted != c.label) AS fn
  FROM classes c JOIN evaluated e USING (task)
  GROUP BY c.task, c.label
)
SELECT *,
  COALESCE(SAFE_DIVIDE(tp, tp + fp), 0) AS precision,
  COALESCE(SAFE_DIVIDE(tp, tp + fn), 0) AS recall,
  COALESCE(SAFE_DIVIDE(2 * tp, 2 * tp + fp + fn), 0) AS f1
FROM counts;

-- Result 1: each class (including rare classes and those never predicted).
SELECT * FROM per_class ORDER BY task, label;

-- Result 2: confusion matrix (actual vs predicted, observed pairs).
SELECT task, actual, predicted, COUNT(*) AS text_count
FROM evaluated GROUP BY task, actual, predicted ORDER BY task, actual, predicted;

-- Result 3: headline metrics; each task has 294 evaluated texts.
WITH accuracy AS (
  SELECT task, COUNT(*) AS evaluated_texts,
    COUNTIF(actual = predicted) AS correct,
    SAFE_DIVIDE(COUNTIF(actual = predicted), COUNT(*)) AS accuracy
  FROM evaluated GROUP BY task
), macro_scores AS (
  SELECT task, COUNT(*) AS classes,
    AVG(precision) AS macro_precision, AVG(recall) AS macro_recall, AVG(f1) AS macro_f1
  FROM per_class GROUP BY task
)
SELECT a.task, a.evaluated_texts, a.correct, m.classes,
  ROUND(a.accuracy, 6) AS accuracy,
  ROUND(100*a.accuracy, 2) AS accuracy_pct,
  ROUND(m.macro_precision, 6) AS macro_precision,
  ROUND(m.macro_recall, 6) AS macro_recall,
  ROUND(m.macro_f1, 6) AS macro_f1,
  ROUND(100*m.macro_f1, 2) AS macro_f1_pct
FROM accuracy a JOIN macro_scores m USING (task)
ORDER BY task;
