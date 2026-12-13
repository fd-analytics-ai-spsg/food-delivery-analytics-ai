select
    order_date,
    city,
    order_hour,
    count(*)                                   as orders,
    countif(order_status = 'cancelled')        as cancelled_orders,
    countif(order_status = 'refunded')         as refunded_orders,
    safe_divide(countif(order_status = 'cancelled'), count(*)) as cancellation_rate,
    safe_divide(countif(order_status = 'refunded'), count(*))  as refund_rate
from {{ ref('fct_orders') }}
group by order_date, city, order_hour
