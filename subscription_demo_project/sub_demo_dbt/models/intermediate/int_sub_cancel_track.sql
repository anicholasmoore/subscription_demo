with cancellation_events as (

    select *
    from {{ ref('stg_sub_demo__subscriber_events') }}
    where event_name in (
        'Cancellation Request',
        'Reverse Cancellation Request',
        'Cancellation'
    )

),

cancellation_requests as (

    select *
    from cancellation_events
    where event_name = 'Cancellation Request'

),

cancellation_outcomes as (

    select *
    from cancellation_events
    where event_name in ('Reverse Cancellation Request', 'Cancellation')

),

pair_candidates as (

    select
        cancellation_requests.event_id as cancellation_request_event_id,
        cancellation_outcomes.event_id as outcome_event_id,
        cancellation_outcomes.event_name as outcome_event_name,
        case
            when cancellation_outcomes.event_name = 'Cancellation'
                then cancellation_requests.renewal_at
        end as cancel_at,
        row_number() over (
            partition by cancellation_outcomes.event_id
            order by
                cancellation_requests.event_at desc,
                cancellation_requests.inserted_at desc,
                cancellation_requests.event_id desc
        ) as outcome_match_rank,
        row_number() over (
            partition by cancellation_requests.event_id
            order by
                cancellation_outcomes.event_at,
                cancellation_outcomes.inserted_at,
                cancellation_outcomes.event_id
        ) as request_match_rank
    from cancellation_requests
    inner join cancellation_outcomes
        on cancellation_requests.subscriber_id = cancellation_outcomes.subscriber_id
        and cancellation_requests.customer_id = cancellation_outcomes.customer_id
        and cancellation_requests.event_at < cancellation_outcomes.event_at
        and cancellation_requests.renewal_at = coalesce(
            cancellation_outcomes.renewal_at,
            cancellation_outcomes.event_at
        )

),

matched_pairs as (

    select
        cancellation_request_event_id,
        outcome_event_id,
        outcome_event_name,
        cancel_at
    from pair_candidates
    where outcome_match_rank = 1
        and request_match_rank = 1

),

pair_attributions as (

    select
        cancellation_request_event_id as event_id,
        cancellation_request_event_id,
        cancel_at,
        false as matching_preceding_cancellation_req
    from matched_pairs

    union all

    select
        outcome_event_id as event_id,
        cancellation_request_event_id,
        cancel_at,
        outcome_event_name = 'Cancellation'
            as matching_preceding_cancellation_req
    from matched_pairs

),

final as (

    select
        cancellation_events.event_id,
        cancellation_events.subscriber_id,
        cancellation_events.customer_id,
        cancellation_events.event_name,
        cancellation_events.event_at,
        cancellation_events.event_date,
        cancellation_events.inserted_at,
        cancellation_events.renewal_at,
        coalesce(
            pair_attributions.cancellation_request_event_id,
            case
                when cancellation_events.event_name = 'Cancellation Request'
                    then cancellation_events.event_id
            end
        ) as cancellation_request_event_id,
        pair_attributions.cancel_at,
        cancellation_events.subscription_id,
        coalesce(
            pair_attributions.matching_preceding_cancellation_req,
            false
        ) as matching_preceding_cancellation_req
    from cancellation_events
    left join pair_attributions
        on cancellation_events.event_id = pair_attributions.event_id

)

select *
from final
