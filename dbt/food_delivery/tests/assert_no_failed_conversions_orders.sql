select order_id, order_timestamp, sales_amount, delivery_time_min
from {{ source('fd_raw', 'orders') }}
where (nullif(trim(order_timestamp), '') is not null
       and safe_cast(order_timestamp as datetime) is null)
   or (nullif(trim(sales_amount), '') is not null
       and safe_cast(sales_amount as numeric) is null)
   or (nullif(trim(delivery_time_min), '') is not null
       and safe_cast(delivery_time_min as float64) is null)
   or (nullif(trim(customer_rating), '') is not null
       and safe_cast(customer_rating as float64) is null)
