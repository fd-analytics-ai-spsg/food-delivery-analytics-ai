-- Fails if the mart drops or multiplies review IDs, misses tags, or lacks order context.
with counts as (
    select count(*) as rows_in_source, count(distinct review_id) as distinct_ids
    from {{ ref('stg_reviews') }}
),
mart as (
    select count(*) as mart_rows, count(distinct review_id) as unique_ids,
           countif(not is_tagged or is_tagged is null) as missing_tags,
           countif(restaurant_id is null or user_id is null or order_date is null) as missing_orders
    from {{ ref('mart_review_insights') }}
)
select *
from counts cross join mart
where rows_in_source != 300000 or distinct_ids != 300000
    or mart_rows != rows_in_source or unique_ids != distinct_ids
    or missing_tags != 0 or missing_orders != 0
