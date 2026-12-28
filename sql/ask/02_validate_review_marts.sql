-- After building both dbt models. Expect 300000, 300000, 300000, 294, 0.
SELECT COUNT(*) AS reviews, COUNT(DISTINCT review_id) AS unique_review_ids,
    COUNTIF(is_tagged) AS tagged_reviews, COUNT(DISTINCT review_text) AS distinct_texts,
    COUNTIF(restaurant_id IS NULL OR user_id IS NULL OR order_date IS NULL) AS unmatched_orders
FROM `fd-analytics-ai-spsg26.fd_marts.mart_review_insights`;

-- Expect 294, 294, 0, one model.
SELECT COUNT(*) AS embedding_rows, COUNT(DISTINCT review_text) AS unique_texts,
    COUNTIF(ARRAY_LENGTH(embedding) != 768 OR embedding IS NULL) AS invalid_dimensions,
    COUNT(DISTINCT model) AS model_count
FROM `fd-analytics-ai-spsg26.fd_marts.mart_review_search_embeddings`;

-- Non-null NLP coverage; this is reported separately from Gemini topics.
SELECT COUNTIF(model_sentiment IS NOT NULL) AS nlp_predictions_present,
       COUNTIF(restaurant_name IS NULL) AS missing_restaurant_names
FROM `fd-analytics-ai-spsg26.fd_marts.mart_review_insights`;
