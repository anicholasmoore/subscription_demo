with tier_metrics as (

    select *
    from {{ ref('int_subscription_daily_tier_metrics') }}
    where program_type <> 'not_subscribed'

)

select
    date_day,
    sum(total_subscriber_count_end_of_period)
        as total_subscriber_count_end_of_period,
    sum(active_campaign_subscriber_count_end_of_period)
        as active_campaign_subscriber_count_end_of_period,
    sum(subscription_payment_count) as subscription_payment_count,
    sum(new_subscription_count) as new_subscription_count,
    sum(resubscription_count) as resubscription_count,
    sum(renewal_count) as renewal_count,
    sum(cancellation_request_count) as cancellation_request_count,
    sum(cancellation_reversal_count) as cancellation_reversal_count,
    sum(completed_cancellation_count) as completed_cancellation_count,
    sum(upgrade_out_count) as upgrade_count,
    sum(downgrade_out_count) as downgrade_count,
    sum(gross_subscription_payment_amount) as gross_subscription_payment_amount,
    sum(discount_subscription_payment_amount)
        as discount_subscription_payment_amount,
    sum(net_subscription_payment_amount) as net_subscription_payment_amount,
    sum(total_subscriber_count_beginning_of_period)
        as total_subscriber_count_beginning_of_period,
    sum(active_campaign_subscriber_count_beginning_of_period)
        as active_campaign_subscriber_count_beginning_of_period
from tier_metrics
group by date_day
