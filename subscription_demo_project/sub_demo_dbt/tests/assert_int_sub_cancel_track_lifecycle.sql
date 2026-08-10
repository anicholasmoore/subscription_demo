with expected_events as (

    select event_id
    from {{ ref('stg_sub_demo__subscriber_events') }}
    where event_name in (
        'Cancellation Request',
        'Reverse Cancellation Request',
        'Cancellation'
    )

),

cancellation_events as (

    select *
    from {{ ref('int_sub_cancel_track') }}

),

cancellation_requests as (

    select *
    from cancellation_events
    where event_name = 'Cancellation Request'

),

key_violations as (

    select coalesce(expected.event_id, actual.event_id) as event_id
    from expected_events as expected
    full outer join cancellation_events as actual
        on expected.event_id = actual.event_id
    where expected.event_id is null
        or actual.event_id is null

),

duplicate_outcomes as (

    select cancellation_request_event_id as event_id
    from cancellation_events
    where event_name in ('Reverse Cancellation Request', 'Cancellation')
        and cancellation_request_event_id is not null
    group by cancellation_request_event_id
    having count(*) > 1

),

semantic_violations as (

    select cancellation_events.event_id
    from cancellation_events
    left join cancellation_requests
        on cancellation_events.cancellation_request_event_id
            = cancellation_requests.event_id
    where (
        cancellation_events.event_name = 'Cancellation Request'
        and (
            cancellation_events.cancellation_request_event_id
                is distinct from cancellation_events.event_id
            or cancellation_events.matching_preceding_cancellation_req
        )
    ) or (
        cancellation_events.event_name in (
            'Reverse Cancellation Request',
            'Cancellation'
        )
        and (
            cancellation_requests.event_id is null
            or cancellation_events.subscriber_id
                is distinct from cancellation_requests.subscriber_id
            or cancellation_events.customer_id
                is distinct from cancellation_requests.customer_id
            or cancellation_events.event_at <= cancellation_requests.event_at
            or cancellation_requests.renewal_at is distinct from coalesce(
                cancellation_events.renewal_at,
                cancellation_events.event_at
            )
        )
    ) or (
        cancellation_events.event_name = 'Reverse Cancellation Request'
        and (
            cancellation_events.cancel_at is not null
            or cancellation_events.matching_preceding_cancellation_req
        )
    ) or (
        cancellation_events.event_name = 'Cancellation'
        and (
            cancellation_events.cancel_at
                is distinct from cancellation_events.event_at
            or not cancellation_events.matching_preceding_cancellation_req
        )
    ) or (
        cancellation_events.event_name = 'Cancellation Request'
        and cancellation_events.cancel_at is not null
        and not exists (
            select 1
            from cancellation_events as completed
            where completed.event_name = 'Cancellation'
                and completed.cancellation_request_event_id
                    = cancellation_events.event_id
                and completed.cancel_at = cancellation_events.cancel_at
        )
    )

)

select 'event key parity' as violation, event_id
from key_violations

union all

select 'cancellation event grain' as violation, event_id
from cancellation_events
group by event_id
having event_id is null or count(*) <> 1

union all

select 'one outcome per request' as violation, event_id
from duplicate_outcomes

union all

select 'cancellation pairing' as violation, event_id
from semantic_violations
