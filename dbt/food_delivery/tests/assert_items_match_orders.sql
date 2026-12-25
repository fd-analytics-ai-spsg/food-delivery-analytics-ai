with items as (
    select order_id,
           count(*)          as lines,
           sum(quantity)     as units,
           sum(line_amount)  as amount
    from {{ ref('stg_order_items') }}
    group by order_id
)


select o.order_id
from {{ ref('fct_orders') }} o
left join items i using (order_id)
where i.order_id is null
   or o.items_count != i.lines
   or o.sales_qty != i.units
   or o.subtotal != i.amount;