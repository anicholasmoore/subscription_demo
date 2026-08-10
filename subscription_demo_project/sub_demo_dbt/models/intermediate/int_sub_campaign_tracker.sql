with subscription_states as (

    select *
    from {{ ref('int_sub_state') }}

),

campaign_keys as (

    select
        subscription_states.event_id,
        subscription_states.subscriber_id,
        subscription_states.customer_id,
        subscription_states.event_at,
        subscription_states.inserted_at,
        subscription_states.campaign_uuid as actual_campaign_uuid,
        last_value(subscription_states.campaign_uuid ignore nulls) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
            rows between unbounded preceding and current row
        ) as last_touch_campaign_uuid,
        first_value(subscription_states.campaign_uuid) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
            rows between unbounded preceding and unbounded following
        ) as acquisition_campaign_uuid
    from subscription_states

),

campaigns as (

    select *
    from {{ ref('stg_sub_demo__dim_campaign') }}

),

final as (

    select
        campaign_keys.event_id,
        campaign_keys.actual_campaign_uuid,
        actual_campaign.campaign_code as actual_campaign_code,
        coalesce(actual_campaign.campaign_name, 'n/a') as actual_campaign_name,
        campaign_keys.last_touch_campaign_uuid,
        last_touch_campaign.campaign_code as last_touch_campaign_code,
        coalesce(last_touch_campaign.campaign_name, 'n/a') as last_touch_campaign_name,
        campaign_keys.acquisition_campaign_uuid,
        acquisition_campaign.campaign_code as acquisition_campaign_code,
        coalesce(
            acquisition_campaign.campaign_name,
            'n/a'
        ) as acquisition_campaign_name
    from campaign_keys
    left join campaigns as actual_campaign
        on campaign_keys.actual_campaign_uuid = actual_campaign.campaign_uuid
    left join campaigns as last_touch_campaign
        on campaign_keys.last_touch_campaign_uuid = last_touch_campaign.campaign_uuid
    left join campaigns as acquisition_campaign
        on campaign_keys.acquisition_campaign_uuid = acquisition_campaign.campaign_uuid

)

select *
from final
