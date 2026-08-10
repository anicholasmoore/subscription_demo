with subscription_intervals as (

    select *
    from {{ ref('int_subscription_state_intervals') }}

),

cancellation_events as (

    select *
    from {{ ref('int_sub_cancel_track') }}

),

tier_changes as (

    select *
    from {{ ref('int_tier_change') }}

),

cancellation_risk_candidates as (

    select
        cancellation_events.event_id,
        cancellation_events.subscriber_id,
        cancellation_events.customer_id,
        cancellation_events.event_name as lifecycle_event_name,
        cancellation_events.event_at as occurred_at,
        cancellation_events.event_date as occurred_date,
        subscription_intervals.subscription_id as context_subscription_id,
        subscription_intervals.program_type as context_program_type,
        cast(null as bigint) as to_subscription_id,
        cast(null as varchar) as to_program_type,
        subscription_intervals.actual_campaign_uuid,
        subscription_intervals.actual_campaign_code,
        subscription_intervals.actual_campaign_name,
        subscription_intervals.last_touch_campaign_uuid,
        subscription_intervals.last_touch_campaign_code,
        subscription_intervals.last_touch_campaign_name,
        subscription_intervals.acquisition_campaign_uuid,
        subscription_intervals.acquisition_campaign_code,
        subscription_intervals.acquisition_campaign_name,
        row_number() over (
            partition by cancellation_events.event_id
            order by subscription_intervals.state_start_at desc
        ) as match_rank
    from cancellation_events
    inner join subscription_intervals
        on cancellation_events.event_name in (
            'Cancellation Request',
            'Reverse Cancellation Request'
        )
        and cancellation_events.subscriber_id = subscription_intervals.subscriber_id
        and cancellation_events.customer_id = subscription_intervals.customer_id
        and cancellation_events.event_at >= subscription_intervals.state_start_at
        and cancellation_events.event_at < subscription_intervals.state_end_at

),

cancellation_risk as (

    select * exclude (match_rank)
    from cancellation_risk_candidates
    where match_rank = 1

),

completed_cancellations as (

    select
        cancellation_events.event_id,
        cancellation_events.subscriber_id,
        cancellation_events.customer_id,
        cancellation_events.event_name as lifecycle_event_name,
        cancellation_events.cancel_at as occurred_at,
        cast(
            timezone(
                '{{ var("business_timezone") }}',
                cancellation_events.cancel_at
            ) as date
        ) as occurred_date,
        subscription_intervals.subscription_id as context_subscription_id,
        subscription_intervals.program_type as context_program_type,
        cast(null as bigint) as to_subscription_id,
        cast(null as varchar) as to_program_type,
        subscription_intervals.actual_campaign_uuid,
        subscription_intervals.actual_campaign_code,
        subscription_intervals.actual_campaign_name,
        subscription_intervals.last_touch_campaign_uuid,
        subscription_intervals.last_touch_campaign_code,
        subscription_intervals.last_touch_campaign_name,
        subscription_intervals.acquisition_campaign_uuid,
        subscription_intervals.acquisition_campaign_code,
        subscription_intervals.acquisition_campaign_name
    from cancellation_events
    inner join subscription_intervals
        on cancellation_events.event_name = 'Cancellation'
        and cancellation_events.matching_preceding_cancellation_req
        and cancellation_events.subscriber_id = subscription_intervals.subscriber_id
        and cancellation_events.customer_id = subscription_intervals.customer_id
        and cancellation_events.cancel_at = subscription_intervals.state_end_at
        and subscription_intervals.cancellation_ind = 1

),

tier_change_candidates as (

    select
        tier_changes.event_id,
        tier_changes.subscriber_id,
        tier_changes.customer_id,
        tier_changes.event_name as lifecycle_event_name,
        tier_changes.effective_at as occurred_at,
        tier_changes.effective_date as occurred_date,
        tier_changes.from_subscription_id as context_subscription_id,
        tier_changes.from_program_type as context_program_type,
        tier_changes.to_subscription_id,
        tier_changes.to_program_type,
        subscription_intervals.actual_campaign_uuid,
        subscription_intervals.actual_campaign_code,
        subscription_intervals.actual_campaign_name,
        subscription_intervals.last_touch_campaign_uuid,
        subscription_intervals.last_touch_campaign_code,
        subscription_intervals.last_touch_campaign_name,
        subscription_intervals.acquisition_campaign_uuid,
        subscription_intervals.acquisition_campaign_code,
        subscription_intervals.acquisition_campaign_name,
        row_number() over (
            partition by tier_changes.event_id
            order by subscription_intervals.state_start_at desc
        ) as match_rank
    from tier_changes
    inner join subscription_intervals
        on tier_changes.subscriber_id = subscription_intervals.subscriber_id
        and tier_changes.customer_id = subscription_intervals.customer_id
        and (
            (
                tier_changes.event_name = 'Upgrade'
                and subscription_intervals.upgrade_ind = 1
                and tier_changes.event_at = subscription_intervals.state_end_at
            )
            or (
                tier_changes.event_name = 'Downgrade'
                and subscription_intervals.downgrade_ind = 1
                and tier_changes.event_at > subscription_intervals.state_start_at
                and tier_changes.event_at < subscription_intervals.state_end_at
            )
        )
    where tier_changes.effective_at is not null

),

tier_movements as (

    select * exclude (match_rank)
    from tier_change_candidates
    where match_rank = 1

),

final as (

    select * from cancellation_risk
    union all
    select * from completed_cancellations
    union all
    select * from tier_movements

)

select *
from final
