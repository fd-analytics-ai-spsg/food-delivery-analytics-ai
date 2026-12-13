select
    safe_cast(id as int64)                                    as restaurant_id,
    nullif(trim(name), '')                                    as restaurant_name,
    nullif(trim(regexp_extract(city, r'^(.*),[^,]*$')), '')   as area,
    regexp_replace(trim(regexp_extract(city, r'([^,]+)$')), r'-\d+$', '') as city,
    safe_cast(nullif(trim(rating), '--') as float64)          as rating,
    -- '50+ ratings' -> 50, '1K+ ratings' -> 1000, 'Too Few Ratings' -> NULL
    safe_cast(regexp_extract(rating_count, r'(\d+)') as int64)
      * if(regexp_contains(rating_count, r'(?i)\d+\s*k'), 1000, 1)
                                                              as rating_count,
    safe_cast(regexp_replace(cost, r'[^0-9.]', '') as numeric) as cost_for_two,
    nullif(trim(cuisine), '')                                 as cuisines,
    trim(split(cuisine, ',')[safe_offset(0)])                 as main_cuisine,
    nullif(trim(address), '')                                 as address
from {{ source('fd_raw', 'restaurants') }}
where safe_cast(id as int64) is not null
qualify row_number() over (partition by safe_cast(id as int64) order by name) = 1
