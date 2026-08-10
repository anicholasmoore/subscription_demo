with subscription_events as (

    select *
    from {{ ref('stg_sub_demo__subscriber_events') }}
    where event_name in ('Subscribe', 'Renew', 'Resubscribe', 'Upgrade')

),

subscription_plans as (

    select *
    from {{ ref('stg_sub_demo__dim_subscription') }}

),

enriched as (

    select
        subscription_events.event_id,
        subscription_events.subscriber_id,
        subscription_events.customer_id,
        subscription_events.event_name,
        subscription_events.event_at,
        subscription_events.event_date,
        subscription_events.inserted_at,
        subscription_events.renewal_at,
        subscription_events.subscription_id,
        subscription_plans.subscription_version_id,
        subscription_plans.program_type,
        subscription_events.pending_subscription_id,
        subscription_events.gross_payment_amount,
        subscription_events.net_payment_amount,
        subscription_events.discount_amount,
        subscription_events.campaign_uuid,
        subscription_events.pending_campaign_code
    from subscription_events
    left join subscription_plans
        on subscription_events.subscription_id = subscription_plans.subscription_id
        and subscription_events.event_date between
            subscription_plans.start_date and subscription_plans.end_date

)

select *
from enriched
