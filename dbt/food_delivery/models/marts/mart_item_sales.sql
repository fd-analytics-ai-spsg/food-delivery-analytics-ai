@'
{{ config(
    materialized = 'table',
    partition_by = {
        'field': 'month_start',
        'data_type': 'date',
        'granularity': 'month'
    },
    cluster_by = ['restaurant_id', 'food_id']
) }}

with item_sales as (

    select
        date_trunc(o.order_date, month) as month_start,
        oi.restaurant_id,
        oi.food_id,

        count(distinct oi.order_id) as total_orders,

        count(*) as total_order_item_lines,

        sum(oi.quantity) as total_quantity_sold,

        sum(oi.line_amount) as total_item_revenue,

        safe_divide(
            sum(oi.line_amount),
            sum(oi.quantity)
        ) as average_selling_price

    from {{ ref('stg_order_items') }} oi

    inner join {{ ref('fct_orders') }} o
        on oi.order_id = o.order_id

    where o.is_delivered = true
      and o.order_date is not null
      and oi.restaurant_id is not null
      and oi.food_id is not null

    group by
        month_start,
        oi.restaurant_id,
        oi.food_id
)

select
    s.month_start,
    s.restaurant_id,
    r.restaurant_name,
    r.city,

    s.food_id,
    f.food_name,
    f.is_veg,

    s.total_orders,
    s.total_order_item_lines,
    s.total_quantity_sold,
    s.total_item_revenue,
    s.average_selling_price

from item_sales s

left join {{ ref('dim_restaurants') }} r
    on s.restaurant_id = r.restaurant_id

left join {{ ref('stg_food') }} f
    on s.food_id = f.food_id
'@ | Set-Content -Encoding utf8 .\models\marts\mart_item_sales.sql