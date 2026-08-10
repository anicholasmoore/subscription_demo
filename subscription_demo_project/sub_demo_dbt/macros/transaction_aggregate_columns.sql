{% macro transaction_aggregate_columns() %}
    count(*) as transaction_count,
    sum(case when transaction_type = 'organic' then 1 else 0 end)
        as organic_transaction_count,
    sum(case when currency_type = 'dollars' then 1 else 0 end)
        as usd_transaction_count,
    sum(case when currency_type = 'gems' then 1 else 0 end)
        as gem_transaction_count,
    sum(case when has_positive_charge then 1 else 0 end)
        as positive_charge_transaction_count,
    sum(
        case
            when is_transaction_subscription_discount_eligible then 1
            else 0
        end
    ) as discount_eligible_transaction_count,
    sum(case when is_subscription_discount_applied then 1 else 0 end)
        as subscription_discount_applied_transaction_count,
    count(distinct customer_id) as purchasing_customer_count,
    sum(case when has_active_subscription then 1 else 0 end)
        as active_subscription_transaction_count,
    count(distinct case when has_active_subscription then customer_id end)
        as active_subscription_purchasing_customer_count,
    sum(gross_usd_amount) as gross_usd_amount,
    sum(discount_usd_amount) as discount_usd_amount,
    sum(net_usd_amount) as net_usd_amount,
    sum(gross_gem_amount) as gross_gem_amount,
    sum(discount_gem_amount) as discount_gem_amount,
    sum(net_gem_amount) as net_gem_amount,
    sum(case when transaction_type = 'organic' then net_usd_amount else 0 end)
        as organic_net_usd_amount,
    sum(case when has_active_subscription then net_usd_amount else 0 end)
        as active_subscription_net_usd_amount
{% endmacro %}
