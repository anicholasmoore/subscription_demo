select
    campaign_uuid,
    campaign_code,
    campaign_name,
    campaign_type,
    benefit_duration_cycles,
    discount_amount,
    valid_start_date,
    valid_end_date
from {{ ref('stg_sub_demo__dim_campaign') }}
