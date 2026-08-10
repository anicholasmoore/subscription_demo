{% macro transaction_metric_columns(source_alias='transaction_metrics') %}
    coalesce({{ source_alias }}.transaction_count, 0) as transaction_count,
    coalesce({{ source_alias }}.organic_transaction_count, 0)
        as organic_transaction_count,
    coalesce({{ source_alias }}.usd_transaction_count, 0) as usd_transaction_count,
    coalesce({{ source_alias }}.gem_transaction_count, 0) as gem_transaction_count,
    coalesce({{ source_alias }}.positive_charge_transaction_count, 0)
        as positive_charge_transaction_count,
    coalesce({{ source_alias }}.discount_eligible_transaction_count, 0)
        as discount_eligible_transaction_count,
    coalesce({{ source_alias }}.subscription_discount_applied_transaction_count, 0)
        as subscription_discount_applied_transaction_count,
    coalesce({{ source_alias }}.purchasing_customer_count, 0)
        as purchasing_customer_count,
    coalesce({{ source_alias }}.active_subscription_transaction_count, 0)
        as active_subscription_transaction_count,
    coalesce(
        {{ source_alias }}.active_subscription_purchasing_customer_count,
        0
    ) as active_subscription_purchasing_customer_count,
    coalesce({{ source_alias }}.gross_usd_amount, 0) as gross_usd_amount,
    coalesce({{ source_alias }}.discount_usd_amount, 0) as discount_usd_amount,
    coalesce({{ source_alias }}.net_usd_amount, 0) as net_usd_amount,
    coalesce({{ source_alias }}.gross_gem_amount, 0) as gross_gem_amount,
    coalesce({{ source_alias }}.discount_gem_amount, 0) as discount_gem_amount,
    coalesce({{ source_alias }}.net_gem_amount, 0) as net_gem_amount,
    coalesce({{ source_alias }}.organic_net_usd_amount, 0) as organic_net_usd_amount,
    coalesce({{ source_alias }}.active_subscription_net_usd_amount, 0)
        as active_subscription_net_usd_amount
{% endmacro %}
