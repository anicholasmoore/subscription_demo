{% macro reporting_period_values(date_alias='dates') -%}
values
    ('daily', {{ date_alias }}.date_day, {{ date_alias }}.date_day, true),
    (
        'weekly',
        {{ date_alias }}.week_start_date,
        {{ date_alias }}.week_end_date,
        {{ date_alias }}.is_complete_week
    ),
    (
        'monthly',
        {{ date_alias }}.month_start_date,
        {{ date_alias }}.month_end_date,
        {{ date_alias }}.is_complete_month
    ),
    (
        'quarterly',
        {{ date_alias }}.quarter_start_date,
        {{ date_alias }}.quarter_end_date,
        {{ date_alias }}.is_complete_quarter
    ),
    (
        'annual',
        {{ date_alias }}.year_start_date,
        {{ date_alias }}.year_end_date,
        {{ date_alias }}.is_complete_year
    )
{%- endmacro %}
