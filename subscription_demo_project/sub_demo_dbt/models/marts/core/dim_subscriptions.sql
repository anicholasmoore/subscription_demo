select
    subscription_version_id,
    subscription_id,
    program_type,
    availability_phase,
    subscription_amount,
    purchase_discount_rate,
    start_date,
    end_date
from {{ ref('stg_sub_demo__dim_subscription') }}
