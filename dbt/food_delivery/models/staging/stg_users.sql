select
    safe_cast(user_id as int64)                         as user_id,
    cast(safe_cast(age as float64) as int64)            as age,
    nullif(trim(gender), '')                            as gender,
    nullif(trim(marital_status), '')                    as marital_status,
    -- fixes the spelling in the source file: 'Self Employeed' -> 'Self Employed'
    nullif(replace(trim(occupation), 'Self Employeed', 'Self Employed'), '') as occupation,
    nullif(trim(monthly_income), '')                    as monthly_income,
    nullif(trim(educational_qualifications), '')        as education,
    cast(safe_cast(family_size as float64) as int64)    as family_size
from {{ source('fd_raw', 'users') }}
where safe_cast(user_id as int64) is not null
