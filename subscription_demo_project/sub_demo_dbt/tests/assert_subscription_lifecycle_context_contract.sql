with expected_lifecycle as (

    select
        event_id,
        event_name as lifecycle_event_name,
        case
            when event_name = 'Cancellation' then cancel_at
            else event_at
        end as occurred_at
    from {{ ref('int_sub_cancel_track') }}
    where event_name in ('Cancellation Request', 'Reverse Cancellation Request')
        or (
            event_name = 'Cancellation'
            and matching_preceding_cancellation_req
        )

    union all

    select
        event_id,
        event_name as lifecycle_event_name,
        effective_at as occurred_at
    from {{ ref('int_tier_change') }}
    where effective_at is not null

),

lifecycle as (

    select *
    from {{ ref('fct_subscription_lifecycle') }}

),

key_violations as (

    select coalesce(expected.event_id, actual.event_id) as event_id
    from expected_lifecycle as expected
    full outer join lifecycle as actual
        on expected.event_id = actual.event_id
    where expected.event_id is null
        or actual.event_id is null

),

context_violations as (

    select lifecycle.event_id
    from lifecycle
    inner join expected_lifecycle as expected
        on lifecycle.event_id = expected.event_id
    left join {{ ref('int_tier_change') }} as tier_changes
        on lifecycle.event_id = tier_changes.event_id
    where lifecycle.lifecycle_event_name
            is distinct from expected.lifecycle_event_name
        or lifecycle.occurred_at is distinct from expected.occurred_at
        or lifecycle.occurred_date is distinct from cast(
            timezone(
                '{{ var("business_timezone") }}',
                lifecycle.occurred_at
            ) as date
        )
        or lifecycle.context_subscription_id is null
        or lifecycle.context_program_type is null
        or (
            lifecycle.lifecycle_event_name in ('Upgrade', 'Downgrade')
            and (
                lifecycle.context_subscription_id
                    is distinct from tier_changes.from_subscription_id
                or lifecycle.context_program_type
                    is distinct from tier_changes.from_program_type
                or lifecycle.to_subscription_id
                    is distinct from tier_changes.to_subscription_id
                or lifecycle.to_program_type
                    is distinct from tier_changes.to_program_type
            )
        )
        or (
            lifecycle.lifecycle_event_name not in ('Upgrade', 'Downgrade')
            and (
                lifecycle.to_subscription_id is not null
                or lifecycle.to_program_type is not null
            )
        )
        or (
            lifecycle.lifecycle_event_name in (
                'Cancellation Request', 'Reverse Cancellation Request'
            )
            and not exists (
                select 1
                from {{ ref('int_subscription_state_intervals') }} as intervals
                where intervals.subscriber_id = lifecycle.subscriber_id
                    and intervals.customer_id = lifecycle.customer_id
                    and lifecycle.occurred_at >= intervals.state_start_at
                    and lifecycle.occurred_at < intervals.state_end_at
                    and intervals.subscription_id
                        = lifecycle.context_subscription_id
            )
        )
        or (
            lifecycle.lifecycle_event_name = 'Cancellation'
            and not exists (
                select 1
                from {{ ref('int_subscription_state_intervals') }} as intervals
                where intervals.subscriber_id = lifecycle.subscriber_id
                    and intervals.customer_id = lifecycle.customer_id
                    and intervals.state_end_at = lifecycle.occurred_at
                    and intervals.cancellation_ind = 1
                    and intervals.subscription_id
                        = lifecycle.context_subscription_id
            )
        )

),

campaign_violations as (

    select lifecycle.event_id
    from lifecycle
    cross join lateral (
        values
            (
                actual_campaign_uuid,
                actual_campaign_code,
                actual_campaign_name
            ),
            (
                last_touch_campaign_uuid,
                last_touch_campaign_code,
                last_touch_campaign_name
            ),
            (
                acquisition_campaign_uuid,
                acquisition_campaign_code,
                acquisition_campaign_name
            )
    ) as context(campaign_uuid, campaign_code, campaign_name)
    left join {{ ref('stg_sub_demo__dim_campaign') }} as campaigns
        on context.campaign_uuid = campaigns.campaign_uuid
    where (
        context.campaign_uuid is null
        and (
            context.campaign_code is not null
            or context.campaign_name is distinct from 'n/a'
        )
    ) or (
        context.campaign_uuid is not null
        and (
            context.campaign_code is distinct from campaigns.campaign_code
            or context.campaign_name is distinct from campaigns.campaign_name
        )
    )

)

select 'lifecycle key parity' as violation, event_id
from key_violations

union all

select 'lifecycle event grain' as violation, event_id
from lifecycle
group by event_id
having event_id is null or count(*) <> 1

union all

select 'lifecycle context' as violation, event_id
from context_violations

union all

select 'campaign triplet' as violation, event_id
from campaign_violations
