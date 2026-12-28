-- Read-only. Verify live schema and presence before building new dbt models.
SELECT table_schema, table_name, column_name, data_type
FROM `fd-analytics-ai-spsg26.fd_marts.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name IN ('mart_restaurant_monthly', 'mart_item_sales', 'mart_review_insights')
UNION ALL
SELECT table_schema, table_name, column_name, data_type
FROM `fd-analytics-ai-spsg26.fd_ai.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name IN ('review_embeddings', 'nlp_predictions', 'review_tags')
ORDER BY table_schema, table_name, column_name;
