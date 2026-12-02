select
    user_id,
    age,
    case
        when age is null then 'Unknown'
        when age < 25 then 'Under 25'
        when age < 35 then '25-34'
        when age < 45 then '35-44'
        else '45 and over'
    end as age_group,
    gender,
    marital_status,
    occupation,
    monthly_income,
    education,
    family_size
from {{ ref('stg_users') }}
