{% macro subscription_kpi_columns() %}
    1.0 * discount_subscription_payment_amount
        / nullif(gross_subscription_payment_amount, 0) as subscription_discount_rate,
    1.0 * opening_cohort_cancellation_count
        / nullif(total_subscriber_count_beginning_of_period, 0) as churn_rate,
    1.0 * net_usd_amount
        / nullif(usd_transaction_count, 0) as average_usd_transaction_value,
    1.0 * active_subscription_net_usd_amount
        / nullif(average_total_subscriber_count, 0) as arpu,
    1.0 * net_subscription_payment_amount
        / nullif(average_total_subscriber_count, 0) as subscription_arpu,
    1.0 * transaction_count
        / nullif(purchasing_customer_count, 0) as transactions_per_purchaser
{% endmacro %}
