{% macro subscription_stock_rollup_columns() %}
    arg_min(total_subscriber_count_beginning_of_period, date_day)
        as total_subscriber_count_beginning_of_period,
    arg_max(total_subscriber_count_end_of_period, date_day)
        as total_subscriber_count_end_of_period,
    avg(total_subscriber_count_end_of_period) as average_total_subscriber_count,
    arg_min(active_campaign_subscriber_count_beginning_of_period, date_day)
        as active_campaign_subscriber_count_beginning_of_period,
    arg_max(active_campaign_subscriber_count_end_of_period, date_day)
        as active_campaign_subscriber_count_end_of_period,
    avg(active_campaign_subscriber_count_end_of_period)
        as average_active_campaign_subscriber_count
{% endmacro %}

{% macro subscription_stock_metric_columns(source_alias='subscription_metrics') %}
    coalesce({{ source_alias }}.total_subscriber_count_beginning_of_period, 0)
        as total_subscriber_count_beginning_of_period,
    coalesce({{ source_alias }}.total_subscriber_count_end_of_period, 0)
        as total_subscriber_count_end_of_period,
    coalesce({{ source_alias }}.average_total_subscriber_count, 0)
        as average_total_subscriber_count,
    coalesce(
        {{ source_alias }}.active_campaign_subscriber_count_beginning_of_period,
        0
    ) as active_campaign_subscriber_count_beginning_of_period,
    coalesce(
        {{ source_alias }}.active_campaign_subscriber_count_end_of_period,
        0
    ) as active_campaign_subscriber_count_end_of_period,
    coalesce({{ source_alias }}.average_active_campaign_subscriber_count, 0)
        as average_active_campaign_subscriber_count
{% endmacro %}
