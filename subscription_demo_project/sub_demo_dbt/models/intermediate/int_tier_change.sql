with all_subscription_events as (

    select
        *,
        lag(subscription_id) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
        ) as preceding_subscription_id
    from {{ ref('stg_sub_demo__subscriber_events') }}

),

tier_change_events as (

    select *
    from all_subscription_events
    where event_name in ('Upgrade', 'Downgrade')

),

renewal_events as (

    select *
    from all_subscription_events
    where event_name = 'Renew'

),

downgrade_renewal_candidates as (

    select
        tier_change_events.event_id as tier_change_event_id,
        renewal_events.event_id as effective_event_id,
        renewal_events.event_at as effective_at,
        renewal_events.event_date as effective_date,
        row_number() over (
            partition by tier_change_events.event_id
            order by
                renewal_events.event_at,
                renewal_events.inserted_at,
                renewal_events.event_id
        ) as renewal_match_rank
    from tier_change_events
    inner join renewal_events
        on tier_change_events.event_name = 'Downgrade'
        and tier_change_events.subscriber_id = renewal_events.subscriber_id
        and tier_change_events.customer_id = renewal_events.customer_id
        and tier_change_events.event_at < renewal_events.event_at
        and tier_change_events.renewal_at = renewal_events.event_at
        and tier_change_events.pending_subscription_id = renewal_events.subscription_id

),

matched_downgrade_renewals as (

    select
        tier_change_event_id,
        effective_event_id,
        effective_at,
        effective_date
    from downgrade_renewal_candidates
    where renewal_match_rank = 1

),

tier_changes as (

    select
        tier_change_events.event_id,
        tier_change_events.subscriber_id,
        tier_change_events.customer_id,
        tier_change_events.event_name,
        tier_change_events.event_at,
        tier_change_events.event_date,
        tier_change_events.inserted_at,
        tier_change_events.renewal_at,
        tier_change_events.gross_payment_amount,
        tier_change_events.net_payment_amount,
        tier_change_events.discount_amount,
        case
            when tier_change_events.event_name = 'Upgrade'
                then tier_change_events.preceding_subscription_id
            when tier_change_events.event_name = 'Downgrade'
                then tier_change_events.subscription_id
        end as from_subscription_id,
        case
            when tier_change_events.event_name = 'Upgrade'
                then tier_change_events.subscription_id
            when tier_change_events.event_name = 'Downgrade'
                then tier_change_events.pending_subscription_id
        end as to_subscription_id,
        case
            when tier_change_events.event_name = 'Upgrade'
                then tier_change_events.event_id
            when tier_change_events.event_name = 'Downgrade'
                then matched_downgrade_renewals.effective_event_id
        end as effective_event_id,
        case
            when tier_change_events.event_name = 'Upgrade'
                then tier_change_events.event_at
            when tier_change_events.event_name = 'Downgrade'
                then matched_downgrade_renewals.effective_at
        end as effective_at,
        case
            when tier_change_events.event_name = 'Upgrade'
                then tier_change_events.event_date
            when tier_change_events.event_name = 'Downgrade'
                then matched_downgrade_renewals.effective_date
        end as effective_date
    from tier_change_events
    left join matched_downgrade_renewals
        on tier_change_events.event_id = matched_downgrade_renewals.tier_change_event_id

),

subscription_plans as (

    select *
    from {{ ref('stg_sub_demo__dim_subscription') }}

),

final as (

    select
        tier_changes.event_id,
        tier_changes.subscriber_id,
        tier_changes.customer_id,
        tier_changes.event_name,
        tier_changes.event_at,
        tier_changes.event_date,
        tier_changes.inserted_at,
        tier_changes.renewal_at,
        tier_changes.gross_payment_amount,
        tier_changes.net_payment_amount,
        tier_changes.discount_amount,
        tier_changes.from_subscription_id,
        from_subscription_plans.program_type as from_program_type,
        tier_changes.to_subscription_id,
        to_subscription_plans.program_type as to_program_type,
        tier_changes.effective_event_id,
        tier_changes.effective_at,
        tier_changes.effective_date
    from tier_changes
    left join subscription_plans as from_subscription_plans
        on tier_changes.from_subscription_id = from_subscription_plans.subscription_id
        and tier_changes.event_date between
            from_subscription_plans.start_date and from_subscription_plans.end_date
    left join subscription_plans as to_subscription_plans
        on tier_changes.to_subscription_id = to_subscription_plans.subscription_id
        and coalesce(
            tier_changes.effective_date,
            cast(
                timezone(
                    '{{ var("business_timezone") }}',
                    tier_changes.renewal_at
                ) as date
            ),
            tier_changes.event_date
        ) between
            to_subscription_plans.start_date and to_subscription_plans.end_date

)

select *
from final
