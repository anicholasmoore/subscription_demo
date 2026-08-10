with subscription_states as (

    select *
    from {{ ref('int_sub_state') }}

),

campaign_tracker as (

    select *
    from {{ ref('int_sub_campaign_tracker') }}

),

completed_cancellations as (

    select
        event_id as cancellation_event_id,
        subscriber_id,
        customer_id,
        cancel_at,
        cast(
            timezone('{{ var("business_timezone") }}', cancel_at)
            as date
        ) as non_renewal_date
    from {{ ref('int_sub_cancel_track') }}
    where event_name = 'Cancellation'
        and matching_preceding_cancellation_req

),

tier_changes as (

    select *
    from {{ ref('int_tier_change') }}

),

sequenced_states as (

    select
        subscription_states.*,
        lag(event_id) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
        ) as preceding_state_event_id
    from subscription_states

),

upgrade_attributions as (

    select distinct
        sequenced_states.preceding_state_event_id as event_id
    from sequenced_states
    inner join tier_changes
        on sequenced_states.event_id = tier_changes.event_id
        and tier_changes.event_name = 'Upgrade'
    where sequenced_states.preceding_state_event_id is not null

),

downgrade_candidates as (

    select
        tier_changes.event_id as tier_change_event_id,
        subscription_states.event_id as state_event_id,
        row_number() over (
            partition by tier_changes.event_id
            order by
                subscription_states.event_at desc,
                subscription_states.inserted_at desc,
                subscription_states.event_id desc
        ) as state_match_rank
    from tier_changes
    inner join subscription_states
        on tier_changes.event_name = 'Downgrade'
        and tier_changes.subscriber_id = subscription_states.subscriber_id
        and tier_changes.customer_id = subscription_states.customer_id
        and tier_changes.event_at > subscription_states.event_at
        and tier_changes.event_at < subscription_states.renewal_at

),

downgrade_attributions as (

    select distinct
        state_event_id as event_id
    from downgrade_candidates
    where state_match_rank = 1

),

cancellation_candidates as (

    select
        completed_cancellations.cancellation_event_id,
        subscription_states.event_id as state_event_id,
        row_number() over (
            partition by completed_cancellations.cancellation_event_id
            order by
                subscription_states.event_at desc,
                subscription_states.inserted_at desc,
                subscription_states.event_id desc
        ) as state_match_rank
    from completed_cancellations
    inner join subscription_states
        on completed_cancellations.subscriber_id = subscription_states.subscriber_id
        and completed_cancellations.customer_id = subscription_states.customer_id
        and completed_cancellations.cancel_at = subscription_states.renewal_at
        and subscription_states.event_at < completed_cancellations.cancel_at

),

cancellation_attributions as (

    select distinct
        state_event_id as event_id
    from cancellation_candidates
    where state_match_rank = 1

),

episode_non_renewals as (

    select
        subscriber_id,
        customer_id,
        max(non_renewal_date) as non_renewal_date
    from completed_cancellations
    group by
        subscriber_id,
        customer_id

),

final as (

    select
        sequenced_states.event_id,
        sequenced_states.subscriber_id,
        sequenced_states.customer_id,
        sequenced_states.event_name,
        sequenced_states.event_at,
        sequenced_states.event_date,
        sequenced_states.inserted_at,
        sequenced_states.renewal_at,
        sequenced_states.subscription_id,
        sequenced_states.subscription_version_id,
        sequenced_states.program_type,
        sequenced_states.pending_subscription_id,
        sequenced_states.gross_payment_amount,
        sequenced_states.net_payment_amount,
        sequenced_states.discount_amount,
        campaign_tracker.actual_campaign_uuid,
        campaign_tracker.actual_campaign_code,
        campaign_tracker.actual_campaign_name,
        campaign_tracker.last_touch_campaign_uuid,
        campaign_tracker.last_touch_campaign_code,
        campaign_tracker.last_touch_campaign_name,
        campaign_tracker.acquisition_campaign_uuid,
        campaign_tracker.acquisition_campaign_code,
        campaign_tracker.acquisition_campaign_name,
        sequenced_states.pending_campaign_code,
        case
            when cancellation_attributions.event_id is not null then 1
            else 0
        end as cancellation_ind,
        case
            when downgrade_attributions.event_id is not null then 1
            else 0
        end as downgrade_ind,
        case
            when upgrade_attributions.event_id is not null then 1
            else 0
        end as upgrade_ind,
        episode_non_renewals.non_renewal_date
    from sequenced_states
    left join campaign_tracker
        on sequenced_states.event_id = campaign_tracker.event_id
    left join cancellation_attributions
        on sequenced_states.event_id = cancellation_attributions.event_id
    left join downgrade_attributions
        on sequenced_states.event_id = downgrade_attributions.event_id
    left join upgrade_attributions
        on sequenced_states.event_id = upgrade_attributions.event_id
    left join episode_non_renewals
        on sequenced_states.subscriber_id = episode_non_renewals.subscriber_id
        and sequenced_states.customer_id = episode_non_renewals.customer_id

)

select *
from final
