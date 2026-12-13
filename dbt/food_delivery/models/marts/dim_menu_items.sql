select
    m.menu_item_id,
    m.restaurant_id,
    m.food_id,
    f.food_name,
    f.is_veg,
    m.price,
    m.cuisines
from {{ ref('stg_menu_items') }} m
left join {{ ref('stg_food') }} f using (food_id)
