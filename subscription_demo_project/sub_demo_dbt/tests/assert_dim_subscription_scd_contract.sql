with sequenced_versions as (

    select
        subscription_version_id,
        subscription_id,
        start_date,
        end_date,
        lag(end_date) over (
            partition by subscription_id
            order by start_date, end_date, subscription_version_id
        ) as prior_end_date
    from {{ ref('stg_sub_demo__dim_subscription') }}

)

select subscription_version_id
from sequenced_versions
where start_date is null
    or end_date is null
    or start_date > end_date
    or prior_end_date >= start_date
