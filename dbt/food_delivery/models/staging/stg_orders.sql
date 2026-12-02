with typed as (
    select
        safe_cast(order_id as int64)                    as order_id,
        safe_cast(order_timestamp as datetime)          as order_datetime,
        safe_cast(order_date as date)                   as order_date,
        safe_cast(user_id as int64)                     as user_id,
        safe_cast(r_id as int64)                        as restaurant_id,
        nullif(trim(regexp_extract(restaurant_city, r'^(.*),[^,]*$')), '')
                                                        as area,
        regexp_replace(trim(regexp_extract(restaurant_city, r'([^,]+)$')), r'-\d+$', '') as city,
        -- 'nan' = no cuisine (3,635 orders from the 99 restaurants without one)
        nullif(nullif(trim(cuisine), ''), 'nan')        as cuisines,
        nullif(trim(split(cuisine, ',')[safe_offset(0)]), 'nan') as main_cuisine,
        safe_cast(items_count as int64)                 as items_count,
        safe_cast(sales_qty as int64)                   as sales_qty,
        safe_cast(subtotal as numeric)                  as subtotal,
        safe_cast(discount as numeric)                  as discount,
        safe_cast(delivery_fee as numeric)              as delivery_fee,
        safe_cast(gst as numeric)                       as gst,
        safe_cast(sales_amount as numeric)              as sales_amount,
        upper(trim(currency))                           as currency,
        nullif(trim(payment_method), '')                as payment_method,
        lower(trim(order_status))                       as order_status,
        safe_cast(customer_rating as float64)           as customer_rating,
        -- '29.0' -> 29 (SAFE_CAST('29.0' AS INT64) would give NULL)
        cast(safe_cast(delivery_time_min as float64) as int64)
                                                        as delivery_time_min
    from {{ source('fd_raw', 'orders') }}
)
select
    *,
    order_status = 'delivered' as is_delivered
from typed
where order_id is not null
qualify row_number() over (partition by order_id order by order_datetime) = 1
