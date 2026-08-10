"""Configuration loading helpers for demo data generators."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time, tzinfo
from decimal import Decimal
from functools import cached_property
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml


PROJECT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CUSTOMER_CONFIG_PATH = Path(__file__).with_name("customer_generation.yml")
DEFAULT_SUBSCRIBER_CONFIG_PATH = Path(__file__).with_name("subscriber_events.yml")
DEFAULT_TRANSACTION_CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "transactions" / "transaction_generation.yml"
)


@dataclass(frozen=True)
class CustomerGeneratorConfig:
    """Typed settings used by customer_gen.py."""

    count: int
    seed: int
    output_path: Path
    min_customer_id: int
    max_customer_id: int
    start_dt: date
    as_of_dt: date
    active_login_days: int
    statuses: dict[str, str]
    memberships: dict[str, str]
    active_rate: float
    paid_rate: float
    ever_subscribed_rate: float
    platform_rates: dict[str, float]
    paid_platform_rates: dict[str, float]
    payer_segments: dict[str, str]
    payer_segment_rates: dict[str, float]
    paid_payer_segment_rates: dict[str, float]
    columns: list[str]


@dataclass(frozen=True)
class SubscriberGeneratorConfig:
    """Typed settings used by subscriber_gen.py and subscriber_validation.py."""

    seed: int
    customers_path: Path
    dim_campaign_path: Path
    dim_subscription_path: Path
    experiment_log_path: Path
    output_path: Path
    summary_output_path: Path
    timezone_name: str
    subscriber_id_namespace: str
    membership_days: int
    max_events_per_customer: int
    paid_membership: str
    customer_subscription_history_column: str
    ever_subscribed_value: str
    never_subscribed_value: str
    customer_statuses: dict[str, str]
    friction_labels: dict[str, str]
    friction_rates: dict[str, float]
    tier_order: list[str]
    tier_prices: dict[str, Decimal]
    initial_program_weights: dict[str, float]
    campaign_codes: list[str]
    population_targets: dict[str, Any]
    seasonality_weights: dict[str, float]
    tenure_rules: dict[str, Any]
    churn_rules: dict[str, Any]
    tier_distribution_targets: dict[str, Any]
    dungeon_master_rules: dict[str, Any]
    campaign_rules: dict[str, Any]
    experiment_rules: dict[str, Any]
    cancellation_reversal_rules: dict[str, Any]
    retention_offer_rules: dict[str, Any]
    subscription_statuses: dict[str, str]
    events: dict[str, str]
    event_time_windows: dict[str, time]
    insert_delay_rules: dict[str, int | float]
    subscription_start_rules: dict[str, int | float]
    payment_amounts: dict[str, Decimal]
    cycle_action_rules: dict[str, int | float]
    cancellation_rules: dict[str, int | float]
    resubscribe_rules: dict[str, int | float]
    columns: list[str]

    @cached_property
    def central_tz(self) -> tzinfo:
        """Return the configured local timezone."""
        return load_timezone(self.timezone_name)


@dataclass(frozen=True)
class TransactionProductWeight:
    """Selection weights for one purchasable product/currency pair."""

    product_nm: str
    currency_type: str
    weights: dict[str, float]


@dataclass(frozen=True)
class TransactionGeneratorConfig:
    """Typed settings used by transaction generation and validation."""

    seed: int
    customers_path: Path
    subscriber_events_path: Path
    dim_product_path: Path
    dim_subscription_path: Path
    output_path: Path
    summary_output_path: Path
    timezone_name: str
    as_of_dt: date
    minimum_total_transactions: int
    payer_segments: dict[str, str]
    subscription_statuses: dict[str, str]
    currency_types: dict[str, str]
    order_statuses: dict[str, str]
    pattern_rates: dict[str, float]
    steady_cadence_days: dict[str, int | float]
    seasons: dict[str, list[int]]
    order_time_window: dict[str, time]
    insert_delay_rules: dict[str, int | float]
    spend_caps: dict[str, Decimal]
    spend_targets: dict[str, Decimal]
    frequency_rules: dict[str, int | float]
    currency_weights_by_segment: dict[str, dict[str, float]]
    subscription_transaction: dict[str, str]
    product_weights: list[TransactionProductWeight]
    columns: list[str]

    @cached_property
    def central_tz(self) -> tzinfo:
        """Return the configured local timezone."""
        return load_timezone(self.timezone_name)


def load_timezone(timezone_name: str) -> tzinfo:
    """Load the configured IANA timezone."""
    return ZoneInfo(timezone_name)


def load_customer_config(
    config_path: Path = DEFAULT_CUSTOMER_CONFIG_PATH,
) -> CustomerGeneratorConfig:
    """Load customer generator settings from YAML."""
    raw_config = _load_yaml(config_path)
    settings = _expect_mapping(raw_config, "config").get("customer_generation")
    if settings is None:
        raise ValueError(
            "customer_generation.yml must contain a customer_generation key."
        )
    settings = _expect_mapping(settings, "customer_generation")

    paths = _expect_mapping(settings["paths"], "customer_generation.paths")
    customer_id = _expect_mapping(
        settings["customer_id"], "customer_generation.customer_id"
    )
    dates = _expect_mapping(settings["dates"], "customer_generation.dates")
    rates = _expect_mapping(settings["rates"], "customer_generation.rates")

    config = CustomerGeneratorConfig(
        count=int(settings["count"]),
        seed=int(settings["seed"]),
        output_path=_project_path(paths["output"]),
        min_customer_id=int(customer_id["min"]),
        max_customer_id=int(customer_id["max"]),
        start_dt=_date_value(dates["start"]),
        as_of_dt=_date_value(dates["as_of"]),
        active_login_days=int(dates["active_login_days"]),
        statuses=_string_mapping(settings["statuses"], "customer_generation.statuses"),
        memberships=_string_mapping(
            settings["memberships"], "customer_generation.memberships"
        ),
        active_rate=float(rates["active"]),
        paid_rate=float(rates["paid"]),
        ever_subscribed_rate=float(rates["ever_subscribed"]),
        platform_rates=_float_mapping(
            settings["platform_rates"], "customer_generation.platform_rates"
        ),
        paid_platform_rates=_float_mapping(
            settings["paid_platform_rates"],
            "customer_generation.paid_platform_rates",
        ),
        payer_segments=_string_mapping(
            settings["payer_segments"], "customer_generation.payer_segments"
        ),
        payer_segment_rates=_float_mapping(
            settings["payer_segment_rates"],
            "customer_generation.payer_segment_rates",
        ),
        paid_payer_segment_rates=_float_mapping(
            settings["paid_payer_segment_rates"],
            "customer_generation.paid_payer_segment_rates",
        ),
        columns=_string_list(settings["columns"], "customer_generation.columns"),
    )
    _validate_customer_config(config)
    return config


def load_subscriber_config(
    config_path: Path = DEFAULT_SUBSCRIBER_CONFIG_PATH,
) -> SubscriberGeneratorConfig:
    """Load subscriber generator settings from YAML."""
    raw_config = _load_yaml(config_path)
    settings = _expect_mapping(raw_config, "config").get("subscriber_events")
    if settings is None:
        raise ValueError("subscriber_events.yml must contain a subscriber_events key.")
    settings = _expect_mapping(settings, "subscriber_events")

    paths = _expect_mapping(settings["paths"], "subscriber_events.paths")
    events = _string_mapping(settings["events"], "subscriber_events.events")
    tier_order = _string_list(settings["tier_order"], "subscriber_events.tier_order")

    config = SubscriberGeneratorConfig(
        seed=int(settings["seed"]),
        customers_path=_project_path(paths["customers"]),
        dim_campaign_path=_project_path(paths["dim_campaign"]),
        dim_subscription_path=_project_path(paths["dim_subscription"]),
        experiment_log_path=_project_path(paths["experiment_log"]),
        output_path=_project_path(paths["output"]),
        summary_output_path=_project_path(paths["summary"]),
        timezone_name=str(settings["timezone"]),
        subscriber_id_namespace=str(settings["subscriber_id_namespace"]),
        membership_days=int(settings["membership_days"]),
        max_events_per_customer=int(settings["max_events_per_customer"]),
        paid_membership=str(settings["paid_membership"]),
        customer_subscription_history_column=str(
            settings["customer_subscription_history"]["column"]
        ),
        ever_subscribed_value=str(settings["customer_subscription_history"]["ever"]),
        never_subscribed_value=str(settings["customer_subscription_history"]["never"]),
        customer_statuses=_string_mapping(
            settings["customer_statuses"], "subscriber_events.customer_statuses"
        ),
        friction_labels=_string_mapping(
            settings["friction_labels"], "subscriber_events.friction_labels"
        ),
        friction_rates=_float_mapping(
            settings["friction_rates"], "subscriber_events.friction_rates"
        ),
        tier_order=tier_order,
        tier_prices=_decimal_mapping(
            settings["tier_prices"], "subscriber_events.tier_prices"
        ),
        initial_program_weights=_float_mapping(
            settings["initial_program_weights"],
            "subscriber_events.initial_program_weights",
        ),
        campaign_codes=_string_list(
            settings.get("campaign_codes", []), "subscriber_events.campaign_codes"
        ),
        population_targets=_expect_mapping(
            settings["population_targets"], "subscriber_events.population_targets"
        ),
        seasonality_weights=_float_mapping(
            settings["seasonality_weights"], "subscriber_events.seasonality_weights"
        ),
        tenure_rules=_expect_mapping(settings["tenure_rules"], "subscriber_events.tenure_rules"),
        churn_rules=_expect_mapping(settings["churn_rules"], "subscriber_events.churn_rules"),
        tier_distribution_targets=_expect_mapping(
            settings["tier_distribution_targets"],
            "subscriber_events.tier_distribution_targets",
        ),
        dungeon_master_rules=_expect_mapping(
            settings["dungeon_master_rules"], "subscriber_events.dungeon_master_rules"
        ),
        campaign_rules=_expect_mapping(
            settings["campaign_rules"], "subscriber_events.campaign_rules"
        ),
        experiment_rules=_expect_mapping(
            settings["experiment_rules"], "subscriber_events.experiment_rules"
        ),
        cancellation_reversal_rules=_expect_mapping(
            settings["cancellation_reversal_rules"],
            "subscriber_events.cancellation_reversal_rules",
        ),
        retention_offer_rules=_expect_mapping(
            settings["retention_offer_rules"],
            "subscriber_events.retention_offer_rules",
        ),
        subscription_statuses=_string_mapping(
            settings["subscription_statuses"],
            "subscriber_events.subscription_statuses",
        ),
        events=events,
        event_time_windows=_time_mapping(
            settings["event_time_windows"], "subscriber_events.event_time_windows"
        ),
        insert_delay_rules=_number_mapping(
            settings["insert_delay_rules"], "subscriber_events.insert_delay_rules"
        ),
        subscription_start_rules=_number_mapping(
            settings["subscription_start_rules"],
            "subscriber_events.subscription_start_rules",
        ),
        payment_amounts=_decimal_mapping(
            settings["payment_amounts"], "subscriber_events.payment_amounts"
        ),
        cycle_action_rules=_number_mapping(
            settings["cycle_action_rules"], "subscriber_events.cycle_action_rules"
        ),
        cancellation_rules=_number_mapping(
            settings["cancellation_rules"], "subscriber_events.cancellation_rules"
        ),
        resubscribe_rules=_number_mapping(
            settings["resubscribe_rules"], "subscriber_events.resubscribe_rules"
        ),
        columns=_string_list(settings["columns"], "subscriber_events.columns"),
    )
    _validate_subscriber_config(config)
    return config


def load_transaction_config(
    config_path: Path = DEFAULT_TRANSACTION_CONFIG_PATH,
) -> TransactionGeneratorConfig:
    """Load transaction generator settings from YAML."""
    raw_config = _load_yaml(config_path)
    settings = _expect_mapping(raw_config, "config").get("transaction_generation")
    if settings is None:
        raise ValueError(
            "transaction_generation.yml must contain a transaction_generation key."
        )
    settings = _expect_mapping(settings, "transaction_generation")

    paths = _expect_mapping(settings["paths"], "transaction_generation.paths")

    config = TransactionGeneratorConfig(
        seed=int(settings["seed"]),
        customers_path=_project_path(paths["customers"]),
        subscriber_events_path=_project_path(paths["subscriber_events"]),
        dim_product_path=_project_path(paths["dim_product"]),
        dim_subscription_path=_project_path(paths["dim_subscription"]),
        output_path=_project_path(paths["output"]),
        summary_output_path=_project_path(paths["summary"]),
        timezone_name=str(settings["timezone"]),
        as_of_dt=_date_value(settings["as_of"]),
        minimum_total_transactions=int(settings["minimum_total_transactions"]),
        payer_segments=_string_mapping(
            settings["payer_segments"], "transaction_generation.payer_segments"
        ),
        subscription_statuses=_string_mapping(
            settings["subscription_statuses"],
            "transaction_generation.subscription_statuses",
        ),
        currency_types=_string_mapping(
            settings["currency_types"], "transaction_generation.currency_types"
        ),
        order_statuses=_string_mapping(
            settings["order_statuses"], "transaction_generation.order_statuses"
        ),
        pattern_rates=_float_mapping(
            settings["pattern_rates"], "transaction_generation.pattern_rates"
        ),
        steady_cadence_days=_number_mapping(
            settings["steady_cadence_days"],
            "transaction_generation.steady_cadence_days",
        ),
        seasons=_month_list_mapping(
            settings["seasons"], "transaction_generation.seasons"
        ),
        order_time_window=_time_mapping(
            settings["order_time_window"],
            "transaction_generation.order_time_window",
        ),
        insert_delay_rules=_number_mapping(
            settings["insert_delay_rules"],
            "transaction_generation.insert_delay_rules",
        ),
        spend_caps=_decimal_mapping(
            settings["spend_caps"], "transaction_generation.spend_caps"
        ),
        spend_targets=_decimal_mapping(
            settings["spend_targets"], "transaction_generation.spend_targets"
        ),
        frequency_rules=_number_mapping(
            settings["frequency_rules"], "transaction_generation.frequency_rules"
        ),
        currency_weights_by_segment=_nested_float_mapping(
            settings["currency_weights_by_segment"],
            "transaction_generation.currency_weights_by_segment",
        ),
        subscription_transaction=_string_mapping(
            settings["subscription_transaction"],
            "transaction_generation.subscription_transaction",
        ),
        product_weights=_transaction_product_weights(
            settings["product_weights"], "transaction_generation.product_weights"
        ),
        columns=_string_list(settings["columns"], "transaction_generation.columns"),
    )
    _validate_transaction_config(config)
    return config


def _load_yaml(config_path: Path) -> dict[str, Any]:
    """Load a YAML document with PyYAML."""
    with config_path.open("r", encoding="utf-8") as config_file:
        loaded = yaml.safe_load(config_file)
    return _expect_mapping(loaded, str(config_path))


def _date_value(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _project_path(value: Any) -> Path:
    path = Path(str(value))
    if path.is_absolute():
        return path
    return PROJECT_DIR / path


def _expect_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a mapping.")
    return value


def _string_mapping(value: Any, label: str) -> dict[str, str]:
    mapping = _expect_mapping(value, label)
    return {str(key): str(item) for key, item in mapping.items()}


def _float_mapping(value: Any, label: str) -> dict[str, float]:
    mapping = _expect_mapping(value, label)
    return {str(key): float(item) for key, item in mapping.items()}


def _number_mapping(value: Any, label: str) -> dict[str, int | float]:
    mapping = _expect_mapping(value, label)
    numbers: dict[str, int | float] = {}
    for key, item in mapping.items():
        number = float(item)
        numbers[str(key)] = int(number) if number.is_integer() else number
    return numbers


def _nested_float_mapping(value: Any, label: str) -> dict[str, dict[str, float]]:
    mapping = _expect_mapping(value, label)
    return {
        str(key): _float_mapping(item, f"{label}.{key}")
        for key, item in mapping.items()
    }


def _decimal_mapping(value: Any, label: str) -> dict[str, Decimal]:
    mapping = _expect_mapping(value, label)
    return {str(key): Decimal(str(item)) for key, item in mapping.items()}


def _string_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list.")
    return [str(item) for item in value]


def _time_mapping(value: Any, label: str) -> dict[str, time]:
    mapping = _expect_mapping(value, label)
    return {str(key): time.fromisoformat(str(item)) for key, item in mapping.items()}


def _month_list_mapping(value: Any, label: str) -> dict[str, list[int]]:
    mapping = _expect_mapping(value, label)
    months_by_label: dict[str, list[int]] = {}
    for key, item in mapping.items():
        if not isinstance(item, list):
            raise ValueError(f"{label}.{key} must be a list.")
        months_by_label[str(key)] = [int(month) for month in item]
    return months_by_label


def _transaction_product_weights(
    value: Any, label: str
) -> list[TransactionProductWeight]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list.")

    items = []
    for index, raw_item in enumerate(value):
        item = _expect_mapping(raw_item, f"{label}[{index}]")
        items.append(
            TransactionProductWeight(
                product_nm=str(item["product_nm"]),
                currency_type=str(item["currency_type"]),
                weights=_float_mapping(item.get("weights", {}), f"{label}[{index}].weights"),
            )
        )
    return items


def _validate_rate_sum(label: str, rates: dict[str, float]) -> None:
    if round(sum(rates.values()), 6) != 1:
        raise ValueError(f"{label} must add up to 1.0.")


def _validate_customer_config(config: CustomerGeneratorConfig) -> None:
    required_status_keys = {"active", "inactive"}
    missing_statuses = required_status_keys - set(config.statuses)
    if missing_statuses:
        raise ValueError(f"Missing customer statuses: {sorted(missing_statuses)}")

    required_membership_keys = {"paid", "free"}
    missing_memberships = required_membership_keys - set(config.memberships)
    if missing_memberships:
        raise ValueError(f"Missing customer memberships: {sorted(missing_memberships)}")

    required_segment_keys = {"no_spend", "any_spend", "high_spend"}
    missing_segments = required_segment_keys - set(config.payer_segments)
    if missing_segments:
        raise ValueError(f"Missing payer segments: {sorted(missing_segments)}")

    for label, rates in {
        "platform_rates": config.platform_rates,
        "paid_platform_rates": config.paid_platform_rates,
        "payer_segment_rates": config.payer_segment_rates,
        "paid_payer_segment_rates": config.paid_payer_segment_rates,
    }.items():
        _validate_rate_sum(label, rates)

    no_spend_label = config.payer_segments["no_spend"]
    if no_spend_label in config.paid_payer_segment_rates:
        raise ValueError("No Spend cannot be included in paid_payer_segment_rates.")
    if config.min_customer_id > config.max_customer_id:
        raise ValueError("customer_id min must be less than or equal to max.")
    if config.count > config.max_customer_id - config.min_customer_id + 1:
        raise ValueError("Customer count exceeds available customer ID range.")
    if config.ever_subscribed_rate < config.paid_rate:
        raise ValueError("ever_subscribed rate must be at least the paid rate.")
    if not set(config.paid_platform_rates).issubset(config.platform_rates):
        raise ValueError("paid_platform_rates must use configured platform labels.")
    if not set(config.paid_payer_segment_rates).issubset(
        config.payer_segment_rates
    ):
        raise ValueError(
            "paid_payer_segment_rates must use configured payer segment labels."
        )
    for column in {"platform", "payer_segment", "subscription_history"}:
        if column not in config.columns:
            raise ValueError(f"customer_generation.columns must include {column}.")


def _validate_subscriber_config(config: SubscriberGeneratorConfig) -> None:
    required_event_keys = {
        "subscribe",
        "renew",
        "upgrade",
        "downgrade",
        "apply_campaign",
        "cancellation_request",
        "reverse_cancellation_request",
        "cancellation",
        "resubscribe",
    }
    missing_events = required_event_keys - set(config.events)
    if missing_events:
        raise ValueError(f"Missing event config keys: {sorted(missing_events)}")

    required_status_keys = {"subscribed", "cancellation_requested", "cancelled"}
    missing_statuses = required_status_keys - set(config.subscription_statuses)
    if missing_statuses:
        raise ValueError(f"Missing subscription statuses: {sorted(missing_statuses)}")

    for column in {
        "subscriber_id",
        "subscription_id",
        "gross_payment_amt",
        "discount_amt",
        "net_payment_amt",
    }:
        if column not in config.columns:
            raise ValueError(f"subscriber_events.columns must include {column}.")
    for insert_delay_key in {"min_milliseconds", "max_milliseconds"}:
        if insert_delay_key not in config.insert_delay_rules:
            raise ValueError(f"insert_delay_rules must include {insert_delay_key}.")
    if (
        config.insert_delay_rules["min_milliseconds"]
        > config.insert_delay_rules["max_milliseconds"]
    ):
        raise ValueError("insert_delay_rules min_milliseconds must be <= max.")
    if "latest_start_max_days" not in config.subscription_start_rules:
        raise ValueError(
            "subscription_start_rules must include latest_start_max_days."
        )
    for amount_key in {"no_payment", "currency_quantize"}:
        if amount_key not in config.payment_amounts:
            raise ValueError(f"payment_amounts must include {amount_key}.")
    for cycle_key in {
        "medium_behavior_cooldown_days",
        "medium_action_probability",
        "high_action_probability",
        "high_second_action_probability",
        "action_start_offset_days",
        "action_end_offset_days",
        "action_spacing_days",
    }:
        if cycle_key not in config.cycle_action_rules:
            raise ValueError(f"cycle_action_rules must include {cycle_key}.")
    for resubscribe_key in {
        "earliest_days_after_cancellation",
        "medium_gap_days",
        "high_gap_days",
        "medium_probability",
        "high_probability",
        "medium_max_cancellations",
    }:
        if resubscribe_key not in config.resubscribe_rules:
            raise ValueError(f"resubscribe_rules must include {resubscribe_key}.")
    for cancellation_key in {
        "return_gap_days",
        "medium_probability",
        "high_probability",
        "request_lead_hours",
        "request_after_cycle_start_minutes",
    }:
        if cancellation_key not in config.cancellation_rules:
            raise ValueError(f"cancellation_rules must include {cancellation_key}.")
    try:
        import uuid

        uuid.UUID(config.subscriber_id_namespace)
    except ValueError as exc:
        raise ValueError("subscriber_id_namespace must be a valid UUID.") from exc
    if set(config.tier_order) != set(config.tier_prices):
        raise ValueError("tier_prices must contain exactly the configured tiers.")
    if set(config.tier_order) != set(config.initial_program_weights):
        raise ValueError(
            "initial_program_weights must contain exactly the configured tiers."
        )
    _validate_rate_sum("friction_rates", config.friction_rates)


def _validate_transaction_config(config: TransactionGeneratorConfig) -> None:
    required_segment_keys = {"no_spend", "any_spend", "high_spend"}
    missing_segments = required_segment_keys - set(config.payer_segments)
    if missing_segments:
        raise ValueError(f"Missing transaction payer segments: {sorted(missing_segments)}")

    required_currency_keys = {"dollars", "gems"}
    missing_currencies = required_currency_keys - set(config.currency_types)
    if missing_currencies:
        raise ValueError(f"Missing transaction currency types: {sorted(missing_currencies)}")

    required_status_keys = {
        "not_subscribed",
        "subscribed",
        "cancellation_requested",
        "cancelled",
    }
    missing_statuses = required_status_keys - set(config.subscription_statuses)
    if missing_statuses:
        raise ValueError(f"Missing transaction subscription statuses: {sorted(missing_statuses)}")

    for spend_cap_key in {
        "high_spend_min_annual_dollars",
        "high_spend_max_annual_dollars",
        "any_spend_max_annual_dollars",
        "daily_dollar_cap",
        "currency_quantize",
    }:
        if spend_cap_key not in config.spend_caps:
            raise ValueError(f"spend_caps must include {spend_cap_key}.")

    for spend_target_key in {
        "high_spend_annual_min",
        "high_spend_annual_max",
        "any_spend_annual_min",
        "any_spend_annual_max",
    }:
        if spend_target_key not in config.spend_targets:
            raise ValueError(f"spend_targets must include {spend_target_key}.")

    for frequency_key in {
        "no_spend_annual_transactions_min",
        "no_spend_annual_transactions_max",
        "any_vs_no_multiplier",
        "high_vs_any_multiplier",
        "min_transactions_per_customer",
        "high_spend_fill_attempt_limit",
        "frequency_ratio_tolerance",
    }:
        if frequency_key not in config.frequency_rules:
            raise ValueError(f"frequency_rules must include {frequency_key}.")

    _validate_rate_sum("pattern_rates", config.pattern_rates)
    for segment in config.payer_segments.values():
        if segment not in config.currency_weights_by_segment:
            raise ValueError(f"Missing currency weights for {segment}.")
        _validate_rate_sum(
            f"currency_weights_by_segment.{segment}",
            config.currency_weights_by_segment[segment],
        )

    if (
        config.insert_delay_rules["min_milliseconds"]
        > config.insert_delay_rules["max_milliseconds"]
    ):
        raise ValueError("transaction insert_delay_rules min_milliseconds must be <= max.")
    if "order_status" in config.columns:
        raise ValueError("order_status is supported internally but must not be output.")
    if config.minimum_total_transactions <= 0:
        raise ValueError("minimum_total_transactions must be positive.")

    dollar_label = config.currency_types["dollars"]
    gem_label = config.currency_types["gems"]
    product_weight_currencies = {item.currency_type for item in config.product_weights}
    if not {dollar_label, gem_label}.issubset(product_weight_currencies):
        raise ValueError("product_weights must include dollar and gem purchases.")
    if not config.product_weights:
        raise ValueError("product_weights cannot be empty.")

    high_min = config.spend_caps["high_spend_min_annual_dollars"]
    high_max = config.spend_caps["high_spend_max_annual_dollars"]
    any_max = config.spend_caps["any_spend_max_annual_dollars"]
    if high_min >= high_max:
        raise ValueError("High Spend annual min must be below the annual max.")
    if config.spend_targets["high_spend_annual_min"] < high_min:
        raise ValueError("High Spend target min must be at least the segment threshold.")
    if config.spend_targets["high_spend_annual_max"] > high_max:
        raise ValueError("High Spend target max cannot exceed the annual ceiling.")
    if config.spend_targets["any_spend_annual_max"] >= any_max:
        raise ValueError("Any Spend target max must stay below the High Spend threshold.")

    for season, months in config.seasons.items():
        if not months:
            raise ValueError(f"Season {season} must contain at least one month.")
        invalid_months = [month for month in months if month < 1 or month > 12]
        if invalid_months:
            raise ValueError(f"Season {season} has invalid months: {invalid_months}")
