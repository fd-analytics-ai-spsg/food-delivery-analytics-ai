select
    order_date,
    city,
    main_cuisine,
    count(*)                                          as orders,
    countif(is_delivered)                             as delivered_orders,
    sum(if(is_delivered, sales_amount, 0))            as gmv,
    sum(if(is_delivered, subtotal - discount, 0))     as net_food_sales,
    sum(if(is_delivered, sales_qty, 0))               as items_sold,
    sum(if(is_delivered, discount, 0))                as discount,
    sum(if(is_delivered, subtotal, 0))                as subtotal,
    safe_divide(sum(if(is_delivered, sales_amount, 0)),
                countif(is_delivered))                as aov
from {{ ref('fct_orders') }}
group by order_date, city, main_cuisine
