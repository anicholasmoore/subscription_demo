{{ config(
    severity='warn',
    tags=['subscription', 'data_quality']
) }}

select
    event_id,
    violation_code,
    violation_detail
from {{ ref('int_subscription_logic_validation') }}
where severity = 'warning'
