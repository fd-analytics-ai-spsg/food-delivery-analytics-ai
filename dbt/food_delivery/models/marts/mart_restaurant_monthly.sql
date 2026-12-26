@'
{{ config(
    materialized = 'table',
    partition_by = {
        'field': 'month_start',
        'data_type': 'date',
        'granularity': 'month'
    },
    cluster_by = ['restaurant_id', 'city']
) }}

with monthly_orders as (

    select
        date_trunc(order_date, month) as month_start,
        restaurant_id,

        count(distinct order_id) as total_orders,

        countif(is_delivered) as delivered_orders,

        countif(order_status = 'cancelled') as cancelled_orders,

        sum(
            if(is_delivered, sales_amount, 0)
        ) as total_gmv,

        sum(
            if(is_delivered, subtotal - discount, 0)
        ) as net_food_sales,

        sum(
            if(is_delivered, sales_qty, 0)
        ) as total_items_sold,

        safe_divide(
            sum(if(is_delivered, sales_amount, 0)),
            countif(is_delivered)
        ) as average_order_value,

        avg(
            if(is_delivered, customer_rating, null)
        ) as average_customer_rating,

        avg(
            if(is_delivered, delivery_time_min, null)
        ) as average_delivery_time_min,

        countif(is_on_time) as on_time_orders

    from {{ ref('fct_orders') }}

    where order_date is not null
      and restaurant_id is not null

    group by
        month_start,
        restaurant_id
)

select
    o.month_start,
    o.restaurant_id,
    r.restaurant_name,
    r.city,
    r.area,
    r.main_cuisine,

    o.total_orders,
    o.delivered_orders,
    o.cancelled_orders,

    o.total_gmv,
    o.net_food_sales,
    o.total_items_sold,
    o.average_order_value,

    o.average_customer_rating,
    o.average_delivery_time_min,
    o.on_time_orders,

    safe_divide(
        o.on_time_orders,
        o.delivered_orders
    ) as on_time_delivery_rate

from monthly_orders o

left join {{ ref('dim_restaurants') }} r
    on o.restaurant_id = r.restaurant_id
'@ | Set-Content -Encoding utf8 .\models\marts\mart_restaurant_monthly.sql