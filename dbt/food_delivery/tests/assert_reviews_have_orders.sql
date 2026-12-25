-- Every review belongs to an order.
-- We don't test review dates against order dates: in this generated data, 57% of
-- reviews are dated before their order (checked on the full files, Dec 1).
select r.review_id, r.order_id
from {{ ref('stg_reviews') }} r
left join {{ ref('fct_orders') }} o using (order_id)
where o.order_id is null;