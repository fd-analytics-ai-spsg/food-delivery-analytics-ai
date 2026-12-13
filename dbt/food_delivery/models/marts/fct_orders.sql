{{ config(
    partition_by = {'field': 'order_date', 'data_type': 'date',
                    'granularity': 'month'},
    cluster_by = ['city', 'order_status', 'restaurant_id']
) }}
select
    order_id,
    order_datetime,
    order_date,
    extract(hour from order_datetime)       as order_hour,
    user_id,
    restaurant_id,
    area,
    city,
    cuisines,
    main_cuisine,
    items_count,
    sales_qty,
    subtotal,
    discount,
    delivery_fee,
    gst,
    sales_amount,
    payment_method,
    order_status,
    is_delivered,
    customer_rating,
    delivery_time_min,
    case when is_delivered then delivery_time_min <= 45 end as is_on_time
from {{ ref('stg_orders') }}
