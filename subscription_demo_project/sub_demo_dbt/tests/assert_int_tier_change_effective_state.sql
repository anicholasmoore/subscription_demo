with sequenced_source as (

    select
        *,
        lag(subscription_id) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
        ) as prior_subscription_id
    from {{ ref('stg_sub_demo__subscriber_events') }}

),

expected_events as (

    select *
    from sequenced_source
    where event_name in ('Upgrade', 'Downgrade')

),

tier_changes as (

    select *
    from {{ ref('int_tier_change') }}

),

key_violations as (

    select coalesce(expected.event_id, actual.event_id) as event_id
    from expected_events as expected
    full outer join tier_changes as actual
        on expected.event_id = actual.event_id
    where expected.event_id is null
        or actual.event_id is null

),

semantic_violations as (

    select tier_changes.event_id
    from tier_changes
    inner join expected_events
        on tier_changes.event_id = expected_events.event_id
    left join sequenced_source as effective_events
        on tier_changes.effective_event_id = effective_events.event_id
    where tier_changes.from_subscription_id is null
        or tier_changes.from_program_type is null
        or tier_changes.to_subscription_id is null
        or tier_changes.to_program_type is null
        or (
            tier_changes.event_name = 'Upgrade'
            and (
                tier_changes.from_subscription_id
                    is distinct from expected_events.prior_subscription_id
                or tier_changes.to_subscription_id
                    is distinct from expected_events.subscription_id
                or tier_changes.effective_event_id
                    is distinct from tier_changes.event_id
                or tier_changes.effective_at
                    is distinct from tier_changes.event_at
                or tier_changes.effective_date
                    is distinct from tier_changes.event_date
            )
        )
        or (
            tier_changes.event_name = 'Downgrade'
            and (
                tier_changes.from_subscription_id
                    is distinct from expected_events.subscription_id
                or tier_changes.to_subscription_id
                    is distinct from expected_events.pending_subscription_id
                or (
                    tier_changes.effective_event_id is null
                    and (
                        tier_changes.effective_at is not null
                        or tier_changes.effective_date is not null
                        or exists (
                            select 1
                            from sequenced_source as missed_renewals
                            where missed_renewals.event_name = 'Renew'
                                and missed_renewals.subscriber_id
                                    = tier_changes.subscriber_id
                                and missed_renewals.customer_id
                                    = tier_changes.customer_id
                                and missed_renewals.event_at
                                    = tier_changes.renewal_at
                                and missed_renewals.subscription_id
                                    = tier_changes.to_subscription_id
                        )
                    )
                )
                or (
                    tier_changes.effective_event_id is not null
                    and (
                        effective_events.event_name is distinct from 'Renew'
                        or effective_events.subscriber_id
                            is distinct from tier_changes.subscriber_id
                        or effective_events.customer_id
                            is distinct from tier_changes.customer_id
                        or effective_events.event_at
                            is distinct from tier_changes.renewal_at
                        or effective_events.subscription_id
                            is distinct from tier_changes.to_subscription_id
                        or tier_changes.effective_at
                            is distinct from effective_events.event_at
                        or tier_changes.effective_date
                            is distinct from effective_events.event_date
                    )
                )
            )
        )

)

select 'event key parity' as violation, event_id
from key_violations

union all

select 'tier-change event grain' as violation, event_id
from tier_changes
group by event_id
having event_id is null or count(*) <> 1

union all

select 'effective tier state' as violation, event_id
from semantic_violations
