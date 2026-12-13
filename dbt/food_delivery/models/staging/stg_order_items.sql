select
    safe_cast(order_item_id as int64)   as order_item_id,
    safe_cast(order_id as int64)        as order_id,
    safe_cast(r_id as int64)            as restaurant_id,
    nullif(trim(f_id), '')              as food_id,
    safe_cast(price as numeric)         as price,
    cast(safe_cast(quantity as float64) as int64) as quantity,
    safe_cast(line_amount as numeric)   as line_amount
from {{ source('fd_raw', 'order_items') }}
