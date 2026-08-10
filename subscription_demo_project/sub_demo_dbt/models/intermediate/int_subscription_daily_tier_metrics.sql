with dates as (

    select date_day
    from {{ ref('int_dates') }}

),

tiers as (

    select distinct
        subscription_id,
        program_type
    from {{ ref('stg_sub_demo__dim_subscription') }}

    union all

    select
        cast(null as bigint) as subscription_id,
        'not_subscribed' as program_type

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

interval_changes as (

    select
        state_start_date as change_date,
        subscription_id,
        program_type,
        1 as total_delta,
        case when actual_campaign_uuid is not null then 1 else 0 end
            as active_campaign_delta
    from subscription_intervals

    union all

    select
        state_end_date_exclusive as change_date,
        subscription_id,
        program_type,
        -1 as total_delta,
        case when actual_campaign_uuid is not null then -1 else 0 end
            as active_campaign_delta
    from subscription_intervals
    where state_end_date_exclusive is not null

),

daily_changes as (

    select
        change_date,
        subscription_id,
        program_type,
        sum(total_delta) as total_delta,
        sum(active_campaign_delta) as active_campaign_delta
    from interval_changes
    group by change_date, subscription_id, program_type

),

date_tiers as (

    select
        dates.date_day,
        tiers.subscription_id,
        tiers.program_type
    from dates
    cross join tiers

),

daily_stock as (

    select
        date_tiers.*,
        sum(coalesce(daily_changes.total_delta, 0)) over (
            partition by date_tiers.subscription_id, date_tiers.program_type
            order by date_tiers.date_day rows unbounded preceding
        ) as total_subscriber_count_end_of_period,
        sum(coalesce(daily_changes.active_campaign_delta, 0)) over (
            partition by date_tiers.subscription_id, date_tiers.program_type
            order by date_tiers.date_day rows unbounded preceding
        ) as active_campaign_subscriber_count_end_of_period
    from date_tiers
    left join daily_changes
        on date_tiers.date_day = daily_changes.change_date
        and date_tiers.subscription_id = daily_changes.subscription_id
        and date_tiers.program_type = daily_changes.program_type

),

state_event_flows as (

    select
        event_date as flow_date,
        subscription_id,
        program_type,
        count(*) as subscription_payment_count,
        count(*) filter (where event_name = 'Subscribe') as new_subscription_count,
        count(*) filter (where event_name = 'Resubscribe') as resubscription_count,
        count(*) filter (where event_name = 'Renew') as renewal_count,
        sum(gross_payment_amount) as gross_subscription_payment_amount,
        sum(discount_amount) as discount_subscription_payment_amount,
        sum(net_payment_amount) as net_subscription_payment_amount
    from subscription_events
    group by event_date, subscription_id, program_type

),

lifecycle_out_flows as (

    select
        occurred_date as flow_date,
        context_subscription_id as subscription_id,
        context_program_type as program_type,
        count(*) filter (
            where lifecycle_event_name = 'Cancellation Request'
        ) as cancellation_request_count,
        count(*) filter (
            where lifecycle_event_name = 'Reverse Cancellation Request'
        ) as cancellation_reversal_count,
        count(*) filter (
            where lifecycle_event_name = 'Cancellation'
        ) as completed_cancellation_count,
        count(*) filter (where lifecycle_event_name = 'Upgrade')
            as upgrade_out_count,
        count(*) filter (where lifecycle_event_name = 'Downgrade')
            as downgrade_out_count
    from lifecycle_events
    group by occurred_date, context_subscription_id, context_program_type

),

lifecycle_in_flows as (

    select
        occurred_date as flow_date,
        to_subscription_id as subscription_id,
        to_program_type as program_type,
        count(*) filter (where lifecycle_event_name = 'Upgrade')
            as upgrade_in_count,
        count(*) filter (where lifecycle_event_name = 'Downgrade')
            as downgrade_in_count
    from lifecycle_events
    where lifecycle_event_name in ('Upgrade', 'Downgrade')
    group by occurred_date, to_subscription_id, to_program_type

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
        coalesce(lifecycle_out_flows.cancellation_request_count, 0)
            as cancellation_request_count,
        coalesce(lifecycle_out_flows.cancellation_reversal_count, 0)
            as cancellation_reversal_count,
        coalesce(lifecycle_out_flows.completed_cancellation_count, 0)
            as completed_cancellation_count,
        coalesce(lifecycle_in_flows.upgrade_in_count, 0) as upgrade_in_count,
        coalesce(lifecycle_out_flows.upgrade_out_count, 0) as upgrade_out_count,
        coalesce(lifecycle_in_flows.downgrade_in_count, 0) as downgrade_in_count,
        coalesce(lifecycle_out_flows.downgrade_out_count, 0) as downgrade_out_count,
        coalesce(state_event_flows.gross_subscription_payment_amount, 0)
            as gross_subscription_payment_amount,
        coalesce(state_event_flows.discount_subscription_payment_amount, 0)
            as discount_subscription_payment_amount,
        coalesce(state_event_flows.net_subscription_payment_amount, 0)
            as net_subscription_payment_amount
    from daily_stock
    left join state_event_flows
        on daily_stock.date_day = state_event_flows.flow_date
        and daily_stock.subscription_id = state_event_flows.subscription_id
        and daily_stock.program_type = state_event_flows.program_type
    left join lifecycle_out_flows
        on daily_stock.date_day = lifecycle_out_flows.flow_date
        and daily_stock.subscription_id = lifecycle_out_flows.subscription_id
        and daily_stock.program_type = lifecycle_out_flows.program_type
    left join lifecycle_in_flows
        on daily_stock.date_day = lifecycle_in_flows.flow_date
        and daily_stock.subscription_id = lifecycle_in_flows.subscription_id
        and daily_stock.program_type = lifecycle_in_flows.program_type

)

select
    *,
    lag(total_subscriber_count_end_of_period, 1, 0) over (
        partition by subscription_id, program_type order by date_day
    ) as total_subscriber_count_beginning_of_period,
    lag(active_campaign_subscriber_count_end_of_period, 1, 0) over (
        partition by subscription_id, program_type order by date_day
    ) as active_campaign_subscriber_count_beginning_of_period
from combined
