with typed as (
    select
        safe_cast(r_id as int64)      as restaurant_id,
        nullif(trim(f_id), '')        as food_id,
        nullif(trim(cuisine), '')     as cuisines,
        safe_cast(price as numeric)   as price
    from {{ source('fd_raw', 'menu') }}
)
select
    concat(cast(restaurant_id as string), '-', food_id)  as menu_item_id,
    restaurant_id,
    food_id,
    any_value(cuisines)  as cuisines,
    min(price)           as price,
    count(*)             as source_rows   -- more than 1 = duplicates in the raw file
from typed
where restaurant_id is not null
  and food_id is not null
  and price > 0
group by restaurant_id, food_id
