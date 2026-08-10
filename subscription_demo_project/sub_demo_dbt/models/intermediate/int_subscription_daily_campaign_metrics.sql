with dates as (

    select date_day
    from {{ ref('int_dates') }}

),

calendar_bounds as (

    select
        min(date_day) as reporting_start_date,
        max(date_day) as reporting_end_date
    from dates

),

subscription_intervals as (

    select *
    from {{ ref('int_subscription_state_intervals') }}

),

subscription_events as (

    select *
    from {{ ref('int_base_sub_model') }}

),

lifecycle_events as (

    select *
    from {{ ref('int_subscription_lifecycle_context') }}

),

state_campaigns as (

    select
        subscription_intervals.state_start_date,
        subscription_intervals.state_end_date_exclusive,
        subscription_intervals.actual_campaign_uuid is not null
            as has_actual_campaign,
        campaigns.*
    from subscription_intervals
    cross join lateral (
        values
            (
                'actual',
                actual_campaign_uuid,
                actual_campaign_code,
                actual_campaign_name
            ),
            (
                'last_touch',
                last_touch_campaign_uuid,
                last_touch_campaign_code,
                last_touch_campaign_name
            ),
            (
                'acquisition',
                acquisition_campaign_uuid,
                acquisition_campaign_code,
                acquisition_campaign_name
            )
    ) as campaigns(campaign_perspective, campaign_uuid, campaign_code, campaign_name)

),

campaign_bounds as (

    select
        campaign_perspective,
        campaign_uuid,
        max(campaign_code) as campaign_code,
        coalesce(max(campaign_name), 'n/a') as campaign_name,
        greatest(
            calendar_bounds.reporting_start_date,
            cast(
                date_trunc(
                    'week',
                    date_trunc('year', min(state_start_date))
                ) as date
            )
        ) as scaffold_start_date,
        least(
            calendar_bounds.reporting_end_date,
            cast(
                date_trunc(
                    'week',
                    date_trunc(
                        'year',
                        max(
                            coalesce(
                                state_end_date_exclusive,
                                calendar_bounds.reporting_end_date
                            )
                        )
                    ) + interval 1 year - interval 1 day
                ) + interval 6 day
                as date
            )
        ) as scaffold_end_date
    from state_campaigns
    cross join calendar_bounds
    group by
        campaign_perspective,
        campaign_uuid,
        calendar_bounds.reporting_start_date,
        calendar_bounds.reporting_end_date

),

interval_changes as (

    select
        state_start_date as change_date,
        campaign_perspective,
        campaign_uuid,
        1 as total_delta,
        case when has_actual_campaign then 1 else 0 end as active_campaign_delta
    from state_campaigns

    union all

    select
        state_end_date_exclusive as change_date,
        campaign_perspective,
        campaign_uuid,
        -1 as total_delta,
        case when has_actual_campaign then -1 else 0 end as active_campaign_delta
    from state_campaigns
    where state_end_date_exclusive is not null

),

daily_changes as (

    select
        change_date,
        campaign_perspective,
        campaign_uuid,
        sum(total_delta) as total_delta,
        sum(active_campaign_delta) as active_campaign_delta
    from interval_changes
    group by change_date, campaign_perspective, campaign_uuid

),

date_campaigns as (

    select
        dates.date_day,
        campaign_bounds.campaign_perspective,
        campaign_bounds.campaign_uuid,
        campaign_bounds.campaign_code,
        campaign_bounds.campaign_name
    from campaign_bounds
    inner join dates
        on dates.date_day between
            campaign_bounds.scaffold_start_date
            and campaign_bounds.scaffold_end_date

),

daily_stock as (

    select
        date_campaigns.*,
        sum(coalesce(daily_changes.total_delta, 0)) over (
            partition by
                date_campaigns.campaign_perspective,
                date_campaigns.campaign_uuid
            order by date_campaigns.date_day rows unbounded preceding
        ) as total_subscriber_count_end_of_period,
        sum(coalesce(daily_changes.active_campaign_delta, 0)) over (
            partition by
                date_campaigns.campaign_perspective,
                date_campaigns.campaign_uuid
            order by date_campaigns.date_day rows unbounded preceding
        ) as active_campaign_subscriber_count_end_of_period
    from date_campaigns
    left join daily_changes
        on date_campaigns.date_day = daily_changes.change_date
        and date_campaigns.campaign_perspective
            = daily_changes.campaign_perspective
        and date_campaigns.campaign_uuid
            is not distinct from daily_changes.campaign_uuid

),

state_event_campaigns as (

    select
        subscription_events.event_date,
        subscription_events.event_name,
        subscription_events.gross_payment_amount,
        subscription_events.discount_amount,
        subscription_events.net_payment_amount,
        campaigns.*
    from subscription_events
    cross join lateral (
        values
            ('actual', actual_campaign_uuid),
            ('last_touch', last_touch_campaign_uuid),
            ('acquisition', acquisition_campaign_uuid)
    ) as campaigns(campaign_perspective, campaign_uuid)

),

state_event_flows as (

    select
        event_date as flow_date,
        campaign_perspective,
        campaign_uuid,
        count(*) as subscription_payment_count,
        count(*) filter (where event_name = 'Subscribe') as new_subscription_count,
        count(*) filter (where event_name = 'Resubscribe') as resubscription_count,
        count(*) filter (where event_name = 'Renew') as renewal_count,
        sum(gross_payment_amount) as gross_subscription_payment_amount,
        sum(discount_amount) as discount_subscription_payment_amount,
        sum(net_payment_amount) as net_subscription_payment_amount
    from state_event_campaigns
    group by event_date, campaign_perspective, campaign_uuid

),

lifecycle_campaigns as (

    select
        lifecycle_events.occurred_date,
        lifecycle_events.lifecycle_event_name,
        campaigns.*
    from lifecycle_events
    cross join lateral (
        values
            ('actual', actual_campaign_uuid),
            ('last_touch', last_touch_campaign_uuid),
            ('acquisition', acquisition_campaign_uuid)
    ) as campaigns(campaign_perspective, campaign_uuid)

),

lifecycle_flows as (

    select
        occurred_date as flow_date,
        campaign_perspective,
        campaign_uuid,
        count(*) filter (
            where lifecycle_event_name = 'Cancellation Request'
        ) as cancellation_request_count,
        count(*) filter (
            where lifecycle_event_name = 'Reverse Cancellation Request'
        ) as cancellation_reversal_count,
        count(*) filter (
            where lifecycle_event_name = 'Cancellation'
        ) as completed_cancellation_count,
        count(*) filter (where lifecycle_event_name = 'Upgrade') as upgrade_count,
        count(*) filter (where lifecycle_event_name = 'Downgrade') as downgrade_count
    from lifecycle_campaigns
    group by occurred_date, campaign_perspective, campaign_uuid

),

combined as (

    select
        daily_stock.*,
        coalesce(state_event_flows.subscription_payment_count, 0)
            as subscription_payment_count,
        coalesce(state_event_flows.new_subscription_count, 0)
            as new_subscription_count,
        coalesce(state_event_flows.resubscription_count, 0)
            as resubscription_count,
        coalesce(state_event_flows.renewal_count, 0) as renewal_count,
        coalesce(lifecycle_flows.cancellation_request_count, 0)
            as cancellation_request_count,
        coalesce(lifecycle_flows.cancellation_reversal_count, 0)
            as cancellation_reversal_count,
        coalesce(lifecycle_flows.completed_cancellation_count, 0)
            as completed_cancellation_count,
        coalesce(lifecycle_flows.upgrade_count, 0) as upgrade_count,
        coalesce(lifecycle_flows.downgrade_count, 0) as downgrade_count,
        coalesce(state_event_flows.gross_subscription_payment_amount, 0)
            as gross_subscription_payment_amount,
        coalesce(state_event_flows.discount_subscription_payment_amount, 0)
            as discount_subscription_payment_amount,
        coalesce(state_event_flows.net_subscription_payment_amount, 0)
            as net_subscription_payment_amount
    from daily_stock
    left join state_event_flows
        on daily_stock.date_day = state_event_flows.flow_date
        and daily_stock.campaign_perspective
            = state_event_flows.campaign_perspective
        and daily_stock.campaign_uuid
            is not distinct from state_event_flows.campaign_uuid
    left join lifecycle_flows
        on daily_stock.date_day = lifecycle_flows.flow_date
        and daily_stock.campaign_perspective = lifecycle_flows.campaign_perspective
        and daily_stock.campaign_uuid
            is not distinct from lifecycle_flows.campaign_uuid

)

select
    *,
    lag(total_subscriber_count_end_of_period, 1, 0) over (
        partition by campaign_perspective, campaign_uuid
        order by date_day
    ) as total_subscriber_count_beginning_of_period,
    lag(active_campaign_subscriber_count_end_of_period, 1, 0) over (
        partition by campaign_perspective, campaign_uuid
        order by date_day
    ) as active_campaign_subscriber_count_beginning_of_period
from combined
