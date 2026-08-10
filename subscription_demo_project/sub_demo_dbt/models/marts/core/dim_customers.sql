select
    customer_id,
    customer_status,
    membership_tier,
    platform,
    payer_segment,
    join_date,
    last_login_date,
    last_updated_date,
    is_active_customer,
    is_paid_member
from {{ ref('stg_sub_demo__customers') }}
