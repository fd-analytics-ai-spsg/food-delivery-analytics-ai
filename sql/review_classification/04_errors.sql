-- Inspect individual disagreements after running the evaluation successfully.
SELECT h.text_id, h.comment, h.reviews AS review_frequency,
       h.sentiment AS actual_sentiment, t.sentiment AS predicted_sentiment,
       h.topic AS actual_topic, t.topic AS predicted_topic,
       h.labeller, t.model, t.tagged_at
FROM `fd-analytics-ai-spsg26.fd_ai.hand_labels` h
LEFT JOIN `fd-analytics-ai-spsg26.fd_ai.review_text_tags` t ON h.comment = t.review_text
WHERE t.review_text IS NULL
  OR LOWER(TRIM(h.sentiment)) IS DISTINCT FROM LOWER(TRIM(t.sentiment))
  OR LOWER(TRIM(h.topic)) IS DISTINCT FROM LOWER(TRIM(t.topic))
ORDER BY h.reviews DESC, h.text_id;
