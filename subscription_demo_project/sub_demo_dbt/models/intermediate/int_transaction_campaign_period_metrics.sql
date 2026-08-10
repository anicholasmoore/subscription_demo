with transactions as (

    select *
    from {{ ref('int_transactions_processed') }}

),

subscription_states as (

    select
        event_id,
        actual_campaign_uuid,
        actual_campaign_code,
        actual_campaign_name,
        last_touch_campaign_uuid,
        last_touch_campaign_code,
        last_touch_campaign_name,
        acquisition_campaign_uuid,
        acquisition_campaign_code,
        acquisition_campaign_name
    from {{ ref('int_base_sub_model') }}

),

dates as (

    select *
    from {{ ref('int_dates') }}

),

campaign_periodized as (

    select
        transactions.*,
        campaigns.*,
        periods.*
    from transactions
    left join subscription_states
        on transactions.active_subscription_state_event_id
            = subscription_states.event_id
    inner join dates
        on transactions.order_date = dates.date_day
    cross join lateral (
        values
            (
                'actual',
                actual_campaign_uuid,
                actual_campaign_code,
                coalesce(actual_campaign_name, 'n/a')
            ),
            (
                'last_touch',
                last_touch_campaign_uuid,
                last_touch_campaign_code,
                coalesce(last_touch_campaign_name, 'n/a')
            ),
            (
                'acquisition',
                acquisition_campaign_uuid,
                acquisition_campaign_code,
                coalesce(acquisition_campaign_name, 'n/a')
            )
    ) as campaigns(campaign_perspective, campaign_uuid, campaign_code, campaign_name)
    cross join lateral (
        {{ reporting_period_values('dates') }}
    ) as periods(time_grain, period_start_date, period_end_date, is_complete_period)

)

select
    time_grain,
    period_start_date,
    max(period_end_date) as period_end_date,
    bool_and(is_complete_period) as is_complete_period,
    campaign_perspective,
    campaign_uuid,
    max(campaign_code) as campaign_code,
    coalesce(max(campaign_name), 'n/a') as campaign_name,
    {{ transaction_aggregate_columns() }}
from campaign_periodized
group by
    time_grain,
    period_start_date,
    campaign_perspective,
    campaign_uuid
