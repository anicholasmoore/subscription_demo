with completed_cancellations as (

    select
        event_id as cancellation_event_id,
        subscriber_id,
        customer_id,
        cast(
            timezone('{{ var("business_timezone") }}', cancel_at)
            as date
        ) as cancellation_date
    from {{ ref('int_sub_cancel_track') }}
    where event_name = 'Cancellation'
        and matching_preceding_cancellation_req

),

dates as (

    select *
    from {{ ref('int_dates') }}

),

periodized as (

    select
        completed_cancellations.*,
        periods.time_grain,
        periods.period_start_date,
        timezone(
            '{{ var("business_timezone") }}',
            cast(periods.period_start_date as timestamp)
        ) as period_start_at
    from completed_cancellations
    inner join dates
        on completed_cancellations.cancellation_date = dates.date_day
    cross join lateral (
        {{ reporting_period_values('dates') }}
    ) as periods(time_grain, period_start_date, period_end_date, is_complete_period)

),

opening_interval_candidates as (

    select
        periodized.cancellation_event_id,
        periodized.subscriber_id,
        periodized.customer_id,
        periodized.time_grain,
        periodized.period_start_date,
        subscription_intervals.subscription_id as bop_subscription_id,
        subscription_intervals.program_type as bop_program_type,
        subscription_intervals.actual_campaign_uuid
            as bop_actual_campaign_uuid,
        subscription_intervals.actual_campaign_code
            as bop_actual_campaign_code,
        subscription_intervals.actual_campaign_name
            as bop_actual_campaign_name,
        subscription_intervals.last_touch_campaign_uuid
            as bop_last_touch_campaign_uuid,
        subscription_intervals.last_touch_campaign_code
            as bop_last_touch_campaign_code,
        subscription_intervals.last_touch_campaign_name
            as bop_last_touch_campaign_name,
        subscription_intervals.acquisition_campaign_uuid
            as bop_acquisition_campaign_uuid,
        subscription_intervals.acquisition_campaign_code
            as bop_acquisition_campaign_code,
        subscription_intervals.acquisition_campaign_name
            as bop_acquisition_campaign_name,
        row_number() over (
            partition by
                periodized.cancellation_event_id,
                periodized.time_grain
            order by
                subscription_intervals.state_start_at desc,
                subscription_intervals.event_id desc
        ) as match_rank
    from periodized
    inner join {{ ref('int_subscription_state_intervals') }} as subscription_intervals
        on periodized.subscriber_id = subscription_intervals.subscriber_id
        and periodized.customer_id = subscription_intervals.customer_id
        and subscription_intervals.state_start_at < periodized.period_start_at
        and subscription_intervals.state_end_at >= periodized.period_start_at
        and subscription_intervals.non_renewal_date
            = periodized.cancellation_date

)

select * exclude (match_rank)
from opening_interval_candidates
where match_rank = 1
