-- Fails if the search table is incomplete or has unexpected vectors.
with expected as (
    select distinct review_text from {{ ref('mart_review_insights') }}
    where review_text is not null
),
actual as (
    select review_text, count(*) as n,
        countif(array_length(embedding) != 768 or embedding is null) as invalid
    from {{ ref('mart_review_search_embeddings') }}
    group by review_text
)
select coalesce(e.review_text, a.review_text) as review_text
from expected e full outer join actual a using (review_text)
where e.review_text is null or a.review_text is null or a.n != 1 or a.invalid != 0
