with monthly as (
    select user_id, date_trunc(order_date, month) as order_month
    from {{ ref('fct_orders') }}
    where is_delivered
    group by user_id, order_month
),
first_month as (
    select user_id, min(order_month) as cohort_month
    from monthly
    group by user_id
),
cohort_size as (
    select cohort_month, count(*) as cohort_users
    from first_month
    group by cohort_month
)
select
    f.cohort_month,
    date_diff(m.order_month, f.cohort_month, month)   as months_since_first,
    count(distinct m.user_id)                         as active_users,
    c.cohort_users,
    safe_divide(count(distinct m.user_id), c.cohort_users) as retention_rate
from monthly m
join first_month f on f.user_id = m.user_id
join cohort_size c on c.cohort_month = f.cohort_month
group by f.cohort_month, months_since_first, c.cohort_users
