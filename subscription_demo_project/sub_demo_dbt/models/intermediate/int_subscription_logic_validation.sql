with events as (

    select *
    from {{ ref('stg_sub_demo__subscriber_events') }}

),

event_after_renewal as (

    select
        event_id,
        'event_after_renewal' as violation_code,
        'error' as severity,
        'event_at exceeds renewal_at' as violation_detail
    from events
    where event_name <> 'Cancellation'
        and event_at > renewal_at

),

billing_windows as (

    select
        event_id,
        subscriber_id,
        customer_id,
        event_at,
        inserted_at,
        renewal_at
    from events
    where event_name in ('Subscribe', 'Resubscribe', 'Renew')
        and event_at < renewal_at

),

overlapping_billing_windows as (

    select
        later.event_id,
        'overlapping_billing_windows' as violation_code,
        'error' as severity,
        concat('overlaps event ', prior.event_id) as violation_detail
    from billing_windows as later
    inner join billing_windows as prior
        on later.customer_id = prior.customer_id
        and prior.event_at < later.renewal_at
        and later.event_at < prior.renewal_at
        and (
            prior.event_at < later.event_at
            or (
                prior.event_at = later.event_at
                and prior.inserted_at < later.inserted_at
            )
            or (
                prior.event_at = later.event_at
                and prior.inserted_at = later.inserted_at
                and prior.event_id < later.event_id
            )
        )
    qualify row_number() over (
        partition by later.event_id
        order by prior.event_at desc, prior.inserted_at desc, prior.event_id desc
    ) = 1

),

sequenced_events as (

    select
        event_id,
        event_name,
        lag(event_name) over (
            partition by customer_id
            order by event_at, inserted_at, event_id
        ) as prior_event_name
    from events

),

invalid_resubscriptions as (

    select
        event_id,
        'resubscribe_without_cancellation' as violation_code,
        'warning' as severity,
        concat('prior event: ', coalesce(prior_event_name, 'none'))
            as violation_detail
    from sequenced_events
    where event_name = 'Resubscribe'
        and prior_event_name is distinct from 'Cancellation'

),

payment_mismatches as (

    select
        event_id,
        'payment_amount_mismatch' as violation_code,
        'error' as severity,
        'gross amount differs from net plus discount' as violation_detail
    from events
    where gross_payment_amount
        is distinct from net_payment_amount + discount_amount

),

campaign_requests as (

    select
        event_id as request_event_id,
        subscriber_id,
        customer_id,
        event_at,
        inserted_at,
        renewal_at,
        pending_campaign_code
    from events
    where event_name = 'Apply Campaign'

),

renew_campaign_matches as (

    select
        renewals.event_id,
        campaign_requests.request_event_id,
        campaign_requests.pending_campaign_code as expected_campaign_code,
        campaigns.campaign_code as actual_campaign_code
    from events as renewals
    left join campaign_requests
        on renewals.subscriber_id = campaign_requests.subscriber_id
        and renewals.customer_id = campaign_requests.customer_id
        and campaign_requests.event_at < renewals.event_at
        and cast(
            timezone(
                '{{ var("business_timezone") }}',
                campaign_requests.renewal_at
            ) as date
        ) = renewals.event_date
    left join {{ ref('stg_sub_demo__dim_campaign') }} as campaigns
        on renewals.campaign_uuid = campaigns.campaign_uuid
    where renewals.event_name = 'Renew'
    qualify row_number() over (
        partition by renewals.event_id
        order by
            campaign_requests.event_at desc nulls last,
            campaign_requests.inserted_at desc nulls last,
            campaign_requests.request_event_id desc nulls last
    ) = 1

),

campaign_mismatches as (

    select
        event_id,
        'campaign_application_mismatch' as violation_code,
        'error' as severity,
        concat(
            'expected ', coalesce(expected_campaign_code, 'null'),
            '; actual ', coalesce(actual_campaign_code, 'null')
        ) as violation_detail
    from renew_campaign_matches
    where request_event_id is not null
        and expected_campaign_code is distinct from actual_campaign_code

),

violations as (

    select * from event_after_renewal
    union all
    select * from overlapping_billing_windows
    union all
    select * from invalid_resubscriptions
    union all
    select * from payment_mismatches
    union all
    select * from campaign_mismatches

)

select
    event_id,
    violation_code,
    severity,
    violation_detail
from violations
