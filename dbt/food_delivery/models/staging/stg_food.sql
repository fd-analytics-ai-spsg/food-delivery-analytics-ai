select
    nullif(trim(f_id), '')                                as food_id,
    -- "Paneer  Tikka" -> "Paneer Tikka" (10,452 names had double spaces)
    nullif(regexp_replace(trim(item), r'\s+', ' '), '')   as food_name,
    lower(trim(veg_or_non_veg)) = 'veg'                   as is_veg
from {{ source('fd_raw', 'food') }}
where nullif(trim(f_id), '') is not null
qualify row_number() over (partition by trim(f_id) order by item) = 1
