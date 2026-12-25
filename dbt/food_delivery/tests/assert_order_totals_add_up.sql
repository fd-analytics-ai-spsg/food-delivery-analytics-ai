select order_id, subtotal, discount, delivery_fee, gst, sales_amount
from {{ ref('fct_orders') }}
where sales_amount != subtotal - discount + delivery_fee + gst;