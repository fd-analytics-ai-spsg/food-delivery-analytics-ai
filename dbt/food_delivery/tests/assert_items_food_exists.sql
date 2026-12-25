-- Every dish in an order exists in the food table.
-- We don't test against the menu: in this generated data, 92% of ordered dishes
-- aren't on that restaurant's menu (checked on the full files, Dec 1).
select oi.order_item_id, oi.food_id
from {{ ref('stg_order_items') }} oi
left join {{ ref('stg_food') }} f using (food_id)
where f.food_id is null;