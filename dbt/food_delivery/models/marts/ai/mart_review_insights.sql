{{ config(
    materialized='table',
    partition_by={'field': 'review_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['city', 'restaurant_id', 'sentiment', 'topic']
) }}

-- One row per review. The order, not the simulated review's customer/restaurant
-- identifiers, is the authoritative link to delivery and restaurant context.
select
    r.review_id,
    r.review_date,
    r.order_id,
    o.order_date,
    o.user_id,
    o.restaurant_id,
    d.restaurant_name,
    o.area,
    o.city,
    o.main_cuisine,
    r.rating,
    r.rating_label,
    r.review_text,
    t.sentiment,
    t.topic,
    coalesce(t.sentiment in ('positive', 'neutral', 'negative')
        and t.topic in ('food quality', 'delivery', 'pricing', 'service', 'packaging', 'other'), false)
        as is_tagged,
    t.model as gemini_model,
    t.tagged_at,
    n.predicted_label as model_sentiment,
    n.model_name as nlp_model_name,
    o.delivery_time_min,
    o.is_on_time
from {{ ref('stg_reviews') }} r
left join {{ ref('fct_orders') }} o on r.order_id = o.order_id
left join {{ ref('dim_restaurants') }} d on o.restaurant_id = d.restaurant_id
left join {{ source('fd_ai', 'review_tags') }} t on r.review_id = t.review_id
left join {{ source('fd_ai', 'nlp_predictions') }} n on r.review_id = n.review_id
