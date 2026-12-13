select
    safe_cast(review_id as int64)        as review_id,
    safe_cast(order_id as int64)         as order_id,
    safe_cast(user_id as int64)          as user_id,
    safe_cast(restaurant_id as int64)    as restaurant_id,
    cast(safe_cast(rating as float64) as int64) as rating,
    nullif(trim(comment), '')            as review_text,
    safe_cast(review_date as date)       as review_date,
    case
        when safe_cast(rating as float64) <= 2 then 'negative'
        when safe_cast(rating as float64) = 3 then 'neutral'
        when safe_cast(rating as float64) >= 4 then 'positive'
    end                                  as rating_label
from {{ source('fd_raw', 'reviews') }}
