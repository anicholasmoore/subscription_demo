with expected_states as (

    select
        event_id,
        subscriber_id,
        customer_id,
        event_at,
        inserted_at,
        campaign_uuid
    from {{ ref('stg_sub_demo__subscriber_events') }}
    where event_name in ('Subscribe', 'Renew', 'Resubscribe', 'Upgrade')

),

campaign_rows as (

    select
        expected.event_id as expected_event_id,
        tracker.*
    from expected_states as expected
    full outer join {{ ref('int_sub_campaign_tracker') }} as tracker
        on expected.event_id = tracker.event_id

),

matched_rows as (

    select
        expected.*,
        tracker.actual_campaign_uuid,
        tracker.actual_campaign_code,
        tracker.actual_campaign_name,
        tracker.last_touch_campaign_uuid,
        tracker.last_touch_campaign_code,
        tracker.last_touch_campaign_name,
        tracker.acquisition_campaign_uuid,
        tracker.acquisition_campaign_code,
        tracker.acquisition_campaign_name,
        row_number() over (
            partition by expected.subscriber_id, expected.customer_id
            order by expected.event_at, expected.inserted_at, expected.event_id
        ) as state_sequence,
        lag(tracker.last_touch_campaign_uuid) over (
            partition by expected.subscriber_id, expected.customer_id
            order by expected.event_at, expected.inserted_at, expected.event_id
        ) as prior_last_touch_campaign_uuid,
        lag(tracker.acquisition_campaign_uuid) over (
            partition by expected.subscriber_id, expected.customer_id
            order by expected.event_at, expected.inserted_at, expected.event_id
        ) as prior_acquisition_campaign_uuid
    from expected_states as expected
    inner join {{ ref('int_sub_campaign_tracker') }} as tracker
        on expected.event_id = tracker.event_id

),

campaign_triplets as (

    select
        matched_rows.event_id,
        perspectives.*
    from matched_rows
    cross join lateral (
        values
            (
                'actual', actual_campaign_uuid,
                actual_campaign_code, actual_campaign_name
            ),
            (
                'last_touch', last_touch_campaign_uuid,
                last_touch_campaign_code, last_touch_campaign_name
            ),
            (
                'acquisition', acquisition_campaign_uuid,
                acquisition_campaign_code, acquisition_campaign_name
            )
    ) as perspectives(
        campaign_perspective,
        campaign_uuid,
        campaign_code,
        campaign_name
    )

),

violations as (

    select
        'event key parity' as violation,
        coalesce(expected_event_id, event_id) as event_id
    from campaign_rows
    where expected_event_id is null
        or event_id is null

    union all

    select 'campaign propagation', event_id
    from matched_rows
    where actual_campaign_uuid is distinct from campaign_uuid
        or (
            state_sequence = 1
            and (
                last_touch_campaign_uuid is distinct from actual_campaign_uuid
                or acquisition_campaign_uuid is distinct from actual_campaign_uuid
            )
        )
        or (
            state_sequence > 1
            and actual_campaign_uuid is not null
            and last_touch_campaign_uuid is distinct from actual_campaign_uuid
        )
        or (
            state_sequence > 1
            and actual_campaign_uuid is null
            and last_touch_campaign_uuid
                is distinct from prior_last_touch_campaign_uuid
        )
        or (
            state_sequence > 1
            and acquisition_campaign_uuid
                is distinct from prior_acquisition_campaign_uuid
        )

    union all

    select 'campaign tracker grain', event_id
    from {{ ref('int_sub_campaign_tracker') }}
    group by event_id
    having event_id is null or count(*) <> 1

    union all

    select 'campaign triplet', triplets.event_id
    from campaign_triplets as triplets
    left join {{ ref('stg_sub_demo__dim_campaign') }} as campaigns
        on triplets.campaign_uuid = campaigns.campaign_uuid
    where (
        triplets.campaign_uuid is null
        and (
            triplets.campaign_code is not null
            or triplets.campaign_name is distinct from 'n/a'
        )
    ) or (
        triplets.campaign_uuid is not null
        and (
            campaigns.campaign_uuid is null
            or triplets.campaign_code is distinct from campaigns.campaign_code
            or triplets.campaign_name is distinct from campaigns.campaign_name
        )
    )

)

select *
from violations
