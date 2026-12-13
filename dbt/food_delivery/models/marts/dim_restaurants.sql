select
    restaurant_id,
    restaurant_name,
    area,
    city,
    rating,
    rating_count,
    cost_for_two,
    cuisines,
    main_cuisine
from {{ ref('stg_restaurants') }}
