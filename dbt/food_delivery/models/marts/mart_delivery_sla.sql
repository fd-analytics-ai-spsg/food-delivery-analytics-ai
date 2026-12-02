select
    order_date,
    city,
    count(*)                                                as delivered_orders,
    approx_quantiles(delivery_time_min, 100)[offset(50)]    as median_delivery_min,
    approx_quantiles(delivery_time_min, 100)[offset(90)]    as p90_delivery_min,
    countif(is_on_time)                                     as on_time_orders,
    safe_divide(countif(is_on_time), count(delivery_time_min)) as on_time_rate
from {{ ref('fct_orders') }}
where is_delivered
group by order_date, city
