SELECT
    order_id,
    sales_amount
FROM {{ ref('fct_orders') }}
WHERE sales_amount < 0
