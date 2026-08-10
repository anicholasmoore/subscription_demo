with expected_intervals as (

    select
        *,
        lead(event_at) over (
            partition by subscriber_id, customer_id
            order by event_at, inserted_at, event_id
        ) as next_state_at
    from {{ ref('int_base_sub_model') }}

),

intervals as (

    select
        *,
        lag(state_end_at) over (
            partition by subscriber_id, customer_id
            order by state_start_at, inserted_at, event_id
        ) as prior_state_end_at
    from {{ ref('int_subscription_state_intervals') }}

),

key_violations as (

    select coalesce(expected.event_id, actual.event_id) as event_id
    from expected_intervals as expected
    full outer join intervals as actual
        on expected.event_id = actual.event_id
    where expected.event_id is null
        or actual.event_id is null

),

bound_violations as (

    select intervals.event_id
    from intervals
    inner join expected_intervals as expected
        on intervals.event_id = expected.event_id
    where intervals.state_start_at is distinct from expected.event_at
        or intervals.state_start_date is distinct from expected.event_date
        or intervals.state_end_at <= intervals.state_start_at
        or intervals.state_end_at is distinct from least(
            coalesce(expected.next_state_at, timestamptz 'infinity'),
            coalesce(
                case when expected.cancellation_ind = 1 then expected.renewal_at end,
                timestamptz 'infinity'
            )
        )
        or (
            intervals.state_end_at = timestamptz 'infinity'
            and intervals.state_end_date_exclusive is not null
        )
        or (
            intervals.state_end_at <> timestamptz 'infinity'
            and intervals.state_end_date_exclusive is distinct from cast(
                timezone(
                    '{{ var("business_timezone") }}',
                    intervals.state_end_at
                ) as date
            )
        )

),

overlap_violations as (

    select event_id
    from intervals
    where prior_state_end_at > state_start_at

)

select 'state key parity' as violation, event_id
from key_violations

union all

select 'state interval grain' as violation, event_id
from intervals
group by event_id
having event_id is null or count(*) <> 1

union all

select 'interval bounds or cancellation cap' as violation, event_id
from bound_violations

union all

select 'overlapping state intervals' as violation, event_id
from overlap_violations
