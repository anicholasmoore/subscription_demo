with expected_states as (

    select event_id
    from {{ ref('stg_sub_demo__subscriber_events') }}
    where event_name in ('Subscribe', 'Renew', 'Resubscribe', 'Upgrade')

),

base_states as (

    select
        *,
        lead(event_name) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
        ) as next_state_event_name
    from {{ ref('int_base_sub_model') }}

),

state_key_violations as (

    select
        coalesce(expected_states.event_id, subscription_states.event_id) as event_id
    from expected_states
    full outer join {{ ref('int_sub_state') }} as subscription_states
        on expected_states.event_id = subscription_states.event_id
    where expected_states.event_id is null
        or subscription_states.event_id is null

    union all

    select coalesce(expected_states.event_id, base_states.event_id) as event_id
    from expected_states
    full outer join base_states
        on expected_states.event_id = base_states.event_id
    where expected_states.event_id is null
        or base_states.event_id is null

),

state_grain_violations as (

    select event_id
    from {{ ref('int_sub_state') }}
    group by event_id
    having event_id is null or count(*) <> 1

    union all

    select event_id
    from base_states
    group by event_id
    having event_id is null or count(*) <> 1

),

completed_cancellations as (

    select *
    from {{ ref('int_sub_cancel_track') }}
    where event_name = 'Cancellation'
        and matching_preceding_cancellation_req

),

tier_changes as (

    select *
    from {{ ref('int_tier_change') }}

),

event_counts as (

    select
        (select count(*) from completed_cancellations)
            as expected_cancellations,
        (select coalesce(sum(cancellation_ind), 0) from base_states)
            as actual_cancellations,
        (select count(*) from tier_changes where event_name = 'Downgrade')
            as expected_downgrades,
        (select coalesce(sum(downgrade_ind), 0) from base_states)
            as actual_downgrades,
        (select count(*) from tier_changes where event_name = 'Upgrade')
            as expected_upgrades,
        (select coalesce(sum(upgrade_ind), 0) from base_states)
            as actual_upgrades

)

select
    'state_key_parity' as violation_type,
    event_id
from state_key_violations

union all

select 'state_grain' as violation_type, event_id
from state_grain_violations

union all

select
    'event_count' as violation_type,
    cast(null as varchar) as event_id
from event_counts
where expected_cancellations is distinct from actual_cancellations
    or expected_downgrades is distinct from actual_downgrades
    or expected_upgrades is distinct from actual_upgrades

union all

select
    'state_attribution' as violation_type,
    base_states.event_id
from base_states
where base_states.subscription_version_id is null
    or base_states.program_type is null
    or (
        base_states.upgrade_ind = 1
        and (
            base_states.event_name not in (
                'Subscribe',
                'Renew',
                'Resubscribe',
                'Upgrade'
            )
            or base_states.next_state_event_name is distinct from 'Upgrade'
        )
    )
    or (
        base_states.cancellation_ind = 1
        and not exists (
            select 1
            from completed_cancellations
            where completed_cancellations.subscriber_id
                = base_states.subscriber_id
                and completed_cancellations.customer_id
                    = base_states.customer_id
                and completed_cancellations.cancel_at = base_states.renewal_at
                and not exists (
                    select 1
                    from base_states as later_states
                    where later_states.subscriber_id = base_states.subscriber_id
                        and later_states.customer_id = base_states.customer_id
                        and later_states.event_at > base_states.event_at
                        and later_states.event_at
                            < completed_cancellations.cancel_at
                )
        )
    )
    or (
        base_states.downgrade_ind = 1
        and not exists (
            select 1
            from tier_changes
            where tier_changes.event_name = 'Downgrade'
                and tier_changes.subscriber_id = base_states.subscriber_id
                and tier_changes.customer_id = base_states.customer_id
                and tier_changes.event_at > base_states.event_at
                and tier_changes.event_at < base_states.renewal_at
                and not exists (
                    select 1
                    from base_states as later_states
                    where later_states.subscriber_id = base_states.subscriber_id
                        and later_states.customer_id = base_states.customer_id
                        and later_states.event_at > base_states.event_at
                        and later_states.event_at < tier_changes.event_at
                )
        )
    )
    or base_states.non_renewal_date is distinct from (
        select max(
            cast(
                timezone(
                    '{{ var("business_timezone") }}',
                    completed_cancellations.cancel_at
                ) as date
            )
        )
        from completed_cancellations
        where completed_cancellations.subscriber_id = base_states.subscriber_id
            and completed_cancellations.customer_id = base_states.customer_id
    )
