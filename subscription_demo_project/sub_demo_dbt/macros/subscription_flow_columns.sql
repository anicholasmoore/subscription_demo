{% macro subscription_flow_rollup_columns(tier_movement=false) %}
    sum(subscription_payment_count) as subscription_payment_count,
    sum(new_subscription_count) as new_subscription_count,
    sum(resubscription_count) as resubscription_count,
    sum(renewal_count) as renewal_count,
    sum(cancellation_request_count) as cancellation_request_count,
    sum(cancellation_reversal_count) as cancellation_reversal_count,
    sum(completed_cancellation_count) as completed_cancellation_count,
    {% if tier_movement %}
    sum(upgrade_in_count) as upgrade_in_count,
    sum(upgrade_out_count) as upgrade_out_count,
    sum(downgrade_in_count) as downgrade_in_count,
    sum(downgrade_out_count) as downgrade_out_count
    {% else %}
    sum(upgrade_count) as upgrade_count,
    sum(downgrade_count) as downgrade_count
    {% endif %}
{% endmacro %}

{% macro subscription_payment_rollup_columns() %}
    sum(gross_subscription_payment_amount) as gross_subscription_payment_amount,
    sum(discount_subscription_payment_amount) as discount_subscription_payment_amount,
    sum(net_subscription_payment_amount) as net_subscription_payment_amount
{% endmacro %}

{% macro subscription_flow_metric_columns(
    source_alias='subscription_metrics',
    tier_movement=false
) %}
    coalesce({{ source_alias }}.subscription_payment_count, 0)
        as subscription_payment_count,
    coalesce({{ source_alias }}.new_subscription_count, 0)
        as new_subscription_count,
    coalesce({{ source_alias }}.resubscription_count, 0)
        as resubscription_count,
    coalesce({{ source_alias }}.renewal_count, 0) as renewal_count,
    coalesce({{ source_alias }}.cancellation_request_count, 0)
        as cancellation_request_count,
    coalesce({{ source_alias }}.cancellation_reversal_count, 0)
        as cancellation_reversal_count,
    coalesce({{ source_alias }}.completed_cancellation_count, 0)
        as completed_cancellation_count,
    {% if tier_movement %}
    coalesce({{ source_alias }}.upgrade_in_count, 0) as upgrade_in_count,
    coalesce({{ source_alias }}.upgrade_out_count, 0) as upgrade_out_count,
    coalesce({{ source_alias }}.downgrade_in_count, 0) as downgrade_in_count,
    coalesce({{ source_alias }}.downgrade_out_count, 0) as downgrade_out_count
    {% else %}
    coalesce({{ source_alias }}.upgrade_count, 0) as upgrade_count,
    coalesce({{ source_alias }}.downgrade_count, 0) as downgrade_count
    {% endif %}
{% endmacro %}

{% macro subscription_payment_metric_columns(source_alias='subscription_metrics') %}
    coalesce({{ source_alias }}.gross_subscription_payment_amount, 0)
        as gross_subscription_payment_amount,
    coalesce({{ source_alias }}.discount_subscription_payment_amount, 0)
        as discount_subscription_payment_amount,
    coalesce({{ source_alias }}.net_subscription_payment_amount, 0)
        as net_subscription_payment_amount
{% endmacro %}
