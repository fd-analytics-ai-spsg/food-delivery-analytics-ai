select order_id, order_status, delivery_time_min
from {{ ref('fct_orders') }}
where delivery_time_min < 0
   or (is_delivered and delivery_time_min is null);