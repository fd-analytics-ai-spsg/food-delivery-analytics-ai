{{ config(materialized='table') }}

-- Use the complete exact-text source assembled from existing and missing vectors.
-- The original per-review embedding table is not changed.
select
    e.review_text,
    e.embedding,
    e.model
from {{ source('fd_ai', 'review_text_embeddings_compact') }} e
join (
    select distinct review_text from {{ ref('mart_review_insights') }}
    where review_text is not null
) m using (review_text)
where e.model = 'gemini-embedding-001'
    and array_length(e.embedding) = 768
    and not exists (select 1 from unnest(e.embedding) v where v is null or is_nan(v) or is_inf(v))
    and exists (select 1 from unnest(e.embedding) v where v != 0)
