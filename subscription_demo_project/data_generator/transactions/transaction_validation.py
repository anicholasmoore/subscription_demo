"""Validation rules for generated transaction rows."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Protocol

from data_generator.shared.config import TransactionGeneratorConfig
from data_generator.transactions.transaction_subscriptions import PaidSubscriptionEvent


UTC_TZ = timezone.utc
SUBSCRIPTION_TRANSACTION_TYPE = "subscription"
ORGANIC_TRANSACTION_TYPE = "organic"


class CustomerRecord(Protocol):
    """Customer fields required by transaction validation."""

    customer_id: str
    platform: str
    payer_segment: str
    join_dt: date
    last_login_dt: date


class ProductRecord(Protocol):
    """Product fields required by transaction validation."""

    product_uuid: str
    product_nm: str
    product_category: str
    is_subscription_discount_eligible: bool
    usd_price: Decimal | None
    gem_cost: Decimal | None


class SubscriptionPlanRecord(Protocol):
    """Subscription fields required by transaction validation."""

    subscription_id: str
    purchase_discount: Decimal


def validate_transactions(
    rows: list[dict[str, str]],
    customers: list[CustomerRecord],
    paid_events: list[PaidSubscriptionEvent],
    products: list[ProductRecord],
    subscription_plans: list[SubscriptionPlanRecord],
    config: TransactionGeneratorConfig,
) -> None:
    """Validate transactions against spend, timing, and source rules."""
    if not rows:
        raise ValueError("Transaction output is empty.")
    if len(rows) < config.minimum_total_transactions:
        raise ValueError(
            f"Transaction output has {len(rows):,} rows; expected at least "
            f"{config.minimum_total_transactions:,}."
        )

    customers_by_id = {customer.customer_id: customer for customer in customers}
    products_by_uuid = {product.product_uuid: product for product in products}
    subscription_discounts = _subscription_discounts(subscription_plans)
    _validate_required_columns(rows, config)
    _validate_transaction_ids(rows)
    _validate_order_statuses(rows, config)
    _validate_transaction_types(rows)
    _validate_subscription_ids(rows, paid_events, subscription_discounts)
    _validate_subscription_event_coverage(rows, paid_events, config)
    _validate_product_references(rows, products_by_uuid, config)
    _validate_row_amounts(rows, config)
    _validate_product_amounts(rows, products_by_uuid, subscription_discounts, config)
    _validate_customer_rules(rows, customers_by_id, config)
    _validate_pattern_distribution(rows, config)
    _validate_frequency_ratios(rows, customers, config)


def _subscription_discounts(
    subscription_plans: list[SubscriptionPlanRecord],
) -> dict[str, Decimal]:
    discounts: dict[str, Decimal] = {}
    for plan in subscription_plans:
        existing = discounts.get(plan.subscription_id)
        if existing is not None and existing != plan.purchase_discount:
            raise ValueError(
                "dim_subscription purchase_discount must be stable by subscription_id "
                f"for transaction validation: {plan.subscription_id}."
            )
        discounts[plan.subscription_id] = plan.purchase_discount
    if not discounts:
        raise ValueError("dim_subscription cannot be empty.")
    return discounts


def _validate_required_columns(
    rows: list[dict[str, str]], config: TransactionGeneratorConfig
) -> None:
    required_columns = set(config.columns)
    for row in rows:
        missing_columns = required_columns - set(row)
        if missing_columns:
            raise ValueError(f"Transaction row is missing: {missing_columns}")


def _validate_transaction_ids(rows: list[dict[str, str]]) -> None:
    transaction_ids = [row["transaction_id"] for row in rows]
    if len(transaction_ids) != len(set(transaction_ids)):
        raise ValueError("Transaction IDs must be unique.")
    for transaction_id in transaction_ids:
        uuid.UUID(transaction_id)


def _validate_order_statuses(
    rows: list[dict[str, str]], config: TransactionGeneratorConfig
) -> None:
    valid_statuses = set(config.order_statuses.values())
    for row in rows:
        order_status = row.get("order_status")
        if order_status and order_status not in valid_statuses:
            raise ValueError(f"Unexpected order_status: {order_status}")


def _validate_transaction_types(rows: list[dict[str, str]]) -> None:
    valid_types = {ORGANIC_TRANSACTION_TYPE, SUBSCRIPTION_TRANSACTION_TYPE}
    for row in rows:
        if row["transaction_type"] not in valid_types:
            raise ValueError(f"Unexpected transaction_type: {row['transaction_type']}")


def _validate_subscription_ids(
    rows: list[dict[str, str]],
    paid_events: list[PaidSubscriptionEvent],
    subscription_discounts: dict[str, Decimal],
) -> None:
    valid_subscription_ids = set(subscription_discounts)
    for event in paid_events:
        if event.subscription_id not in valid_subscription_ids:
            raise ValueError(f"Unexpected subscription_id: {event.subscription_id}")
    for row in rows:
        subscription_id = row.get("subscription_id_at_order", "")
        if subscription_id and subscription_id not in valid_subscription_ids:
            raise ValueError(f"Unexpected subscription_id at transaction order: {subscription_id}")


def _validate_subscription_event_coverage(
    rows: list[dict[str, str]],
    paid_events: list[PaidSubscriptionEvent],
    config: TransactionGeneratorConfig,
) -> None:
    expected_events = {event.event_id: event for event in paid_events}
    subscription_rows = [
        row for row in rows if row["transaction_type"] == SUBSCRIPTION_TRANSACTION_TYPE
    ]
    subscription_event_ids = [row["source_event_id"] for row in subscription_rows]
    if len(subscription_event_ids) != len(set(subscription_event_ids)):
        raise ValueError("Subscriber events cannot map to multiple transactions.")
    missing_event_ids = set(expected_events) - set(subscription_event_ids)
    unexpected_event_ids = set(subscription_event_ids) - set(expected_events)
    if missing_event_ids:
        raise ValueError(
            f"Missing subscription transactions for events: {sorted(missing_event_ids)[:5]}"
        )
    if unexpected_event_ids:
        raise ValueError(
            f"Unexpected subscription source_event_id values: {sorted(unexpected_event_ids)[:5]}"
        )

    quantize_value = config.spend_caps["currency_quantize"]
    for row in subscription_rows:
        event = expected_events[row["source_event_id"]]
        if Decimal(row["raw_cost_value"]) != event.gross_payment_amt.quantize(quantize_value):
            raise ValueError(f"Subscription raw amount mismatch for {row['transaction_id']}.")
        if Decimal(row["discount_amount"]) != event.discount_amt.quantize(quantize_value):
            raise ValueError(f"Subscription discount mismatch for {row['transaction_id']}.")
        if Decimal(row["final_charge_amount"]) != event.net_payment_amt.quantize(quantize_value):
            raise ValueError(f"Subscription net amount mismatch for {row['transaction_id']}.")


def _validate_product_references(
    rows: list[dict[str, str]],
    products_by_uuid: dict[str, ProductRecord],
    config: TransactionGeneratorConfig,
) -> None:
    for row in rows:
        if row["transaction_type"] == SUBSCRIPTION_TRANSACTION_TYPE:
            if row["product_uuid"]:
                raise ValueError("Subscription transactions cannot carry product_uuid.")
            if not row["source_event_id"]:
                raise ValueError("Subscription transactions must carry source_event_id.")
            continue

        if row["source_event_id"]:
            raise ValueError("Organic transactions cannot carry source_event_id.")
        product = products_by_uuid.get(row["product_uuid"])
        if product is None:
            raise ValueError(f"Unknown product_uuid: {row['product_uuid']}")
        if row["transaction_description"] != product.product_nm:
            raise ValueError(f"Product description mismatch for {row['transaction_id']}.")
        if row.get("item_category") and row["item_category"] != product.product_category:
            raise ValueError(f"Product category mismatch for {row['transaction_id']}.")
        if row["currency_type"] == config.currency_types["dollars"] and product.usd_price is None:
            raise ValueError(f"{product.product_nm} cannot be sold for dollars.")
        if row["currency_type"] == config.currency_types["gems"] and product.gem_cost is None:
            raise ValueError(f"{product.product_nm} cannot be sold for gems.")


def _validate_row_amounts(
    rows: list[dict[str, str]], config: TransactionGeneratorConfig
) -> None:
    dollar_label = config.currency_types["dollars"]
    gem_label = config.currency_types["gems"]
    quantize_value = config.spend_caps["currency_quantize"]

    for row in rows:
        currency_type = row["currency_type"]
        raw_cost = Decimal(row["raw_cost_value"])
        discount = Decimal(row["discount_amount"])
        final_charge = Decimal(row["final_charge_amount"])

        if currency_type == dollar_label:
            expected_final = (raw_cost - discount).quantize(quantize_value)
            if final_charge != expected_final:
                raise ValueError(
                    f"Final charge mismatch for transaction {row['transaction_id']}."
                )
        elif currency_type == gem_label:
            if discount != 0 or final_charge != raw_cost:
                raise ValueError(
                    f"Gem transaction {row['transaction_id']} cannot carry a discount."
                )
        else:
            raise ValueError(f"Unexpected currency_type: {currency_type}")


def _validate_product_amounts(
    rows: list[dict[str, str]],
    products_by_uuid: dict[str, ProductRecord],
    subscription_discounts: dict[str, Decimal],
    config: TransactionGeneratorConfig,
) -> None:
    dollar_label = config.currency_types["dollars"]
    gem_label = config.currency_types["gems"]
    quantize_value = config.spend_caps["currency_quantize"]
    active_statuses = {
        config.subscription_statuses["subscribed"],
        config.subscription_statuses["cancellation_requested"],
    }

    for row in rows:
        if row["transaction_type"] != ORGANIC_TRANSACTION_TYPE:
            continue

        product = products_by_uuid[row["product_uuid"]]
        raw_cost = Decimal(row["raw_cost_value"])
        discount = Decimal(row["discount_amount"])

        if row["currency_type"] == dollar_label:
            expected_raw = product.usd_price.quantize(quantize_value)  # type: ignore[union-attr]
            if raw_cost != expected_raw:
                raise ValueError(f"Product USD price mismatch for {row['transaction_id']}.")

            expected_discount = Decimal("0").quantize(quantize_value)
            subscription_id = row.get("subscription_id_at_order", "")
            if (
                product.is_subscription_discount_eligible
                and row["subscription_status"] in active_statuses
                and subscription_id
            ):
                expected_discount = (raw_cost * subscription_discounts[subscription_id]).quantize(
                    quantize_value
                )
            if discount != expected_discount:
                raise ValueError(f"Product discount mismatch for {row['transaction_id']}.")

        if row["currency_type"] == gem_label:
            expected_raw = Decimal(product.gem_cost)  # type: ignore[arg-type]
            if raw_cost != expected_raw:
                raise ValueError(f"Product gem price mismatch for {row['transaction_id']}.")


def _validate_customer_rules(
    rows: list[dict[str, str]],
    customers_by_id: dict[str, CustomerRecord],
    config: TransactionGeneratorConfig,
) -> None:
    daily_dollar_spend: dict[tuple[str, date], Decimal] = {}
    organic_dollar_spend_by_customer: Counter[str] = Counter()
    organic_calendar_spend: Counter[tuple[str, int]] = Counter()

    dollar_label = config.currency_types["dollars"]
    no_spend_label = config.payer_segments["no_spend"]
    any_spend_label = config.payer_segments["any_spend"]
    high_spend_label = config.payer_segments["high_spend"]
    daily_dollar_cap = config.spend_caps["daily_dollar_cap"]
    any_annual_cap = config.spend_caps["any_spend_max_annual_dollars"]
    high_annual_min = config.spend_caps["high_spend_min_annual_dollars"]
    high_annual_max = config.spend_caps["high_spend_max_annual_dollars"]

    for row in rows:
        customer = customers_by_id.get(row["customer_id"])
        if customer is None:
            raise ValueError(f"Unknown customer_id in transactions: {row['customer_id']}")
        if row["platform"] != customer.platform:
            raise ValueError(f"Platform mismatch for customer {customer.customer_id}.")

        order_dt = parse_utc_datetime(row["order_dttm"])
        insert_dt = parse_utc_datetime(row["insert_dttm"])
        _validate_insert_delay(row["transaction_id"], order_dt, insert_dt, config)

        local_order_dt = order_dt.astimezone(config.central_tz)
        latest_valid_order_dt = (
            customer.last_login_dt
            if row["transaction_type"] == ORGANIC_TRANSACTION_TYPE
            else config.as_of_dt
        )
        if not customer.join_dt <= local_order_dt.date() <= latest_valid_order_dt:
            raise ValueError(
                f"Transaction {row['transaction_id']} is outside customer active dates."
            )

        final_charge = Decimal(row["final_charge_amount"])
        if row["currency_type"] == dollar_label:
            day_key = (customer.customer_id, local_order_dt.date())
            daily_dollar_spend[day_key] = daily_dollar_spend.get(day_key, Decimal("0")) + final_charge
            if daily_dollar_spend[day_key] > daily_dollar_cap:
                raise ValueError(
                    f"Daily dollar cap exceeded for customer {customer.customer_id}."
                )

            if row["transaction_type"] == ORGANIC_TRANSACTION_TYPE:
                if customer.payer_segment == no_spend_label:
                    raise ValueError("No Spend customers cannot spend dollars.")
                organic_dollar_spend_by_customer[customer.customer_id] += final_charge
                organic_calendar_spend[(customer.customer_id, local_order_dt.year)] += final_charge

        if (
            customer.payer_segment == no_spend_label
            and row["transaction_type"] == ORGANIC_TRANSACTION_TYPE
            and row.get("item_category") == "Gems"
        ):
            raise ValueError("No Spend customers cannot buy gems.")

    for customer in customers_by_id.values():
        spend = organic_dollar_spend_by_customer[customer.customer_id]
        active_years = active_years_for_customer(customer)
        annualized_spend = spend / Decimal(str(active_years))

        if customer.payer_segment == no_spend_label and spend != 0:
            raise ValueError("No Spend customers must have zero organic dollar spend.")
        if customer.payer_segment == any_spend_label:
            if spend <= 0:
                raise ValueError("Any Spend customers must have organic dollar spend.")
            if annualized_spend >= any_annual_cap:
                raise ValueError(
                    f"Any Spend customer {customer.customer_id} exceeded annual threshold."
                )
        if customer.payer_segment == high_spend_label:
            if annualized_spend < high_annual_min:
                raise ValueError(
                    f"High Spend customer {customer.customer_id} missed annual threshold."
                )
            if annualized_spend > high_annual_max:
                raise ValueError(
                    f"High Spend customer {customer.customer_id} exceeded annual ceiling."
                )

    for (customer_id, calendar_year), spend in organic_calendar_spend.items():
        if spend > high_annual_max:
            raise ValueError(
                f"Organic calendar-year spend exceeded cap for {customer_id} in "
                f"{calendar_year}."
            )


def _validate_insert_delay(
    transaction_id: str,
    order_dt: datetime,
    insert_dt: datetime,
    config: TransactionGeneratorConfig,
) -> None:
    delay_ms = (
        insert_dt.astimezone(UTC_TZ) - order_dt.astimezone(UTC_TZ)
    ).total_seconds() * 1000
    min_delay_ms = float(config.insert_delay_rules["min_milliseconds"])
    max_delay_ms = float(config.insert_delay_rules["max_milliseconds"])
    if not min_delay_ms <= delay_ms <= max_delay_ms:
        raise ValueError(
            f"insert_dttm delay for {transaction_id} must be between "
            f"{min_delay_ms:g} and {max_delay_ms:g} milliseconds."
        )


def _validate_pattern_distribution(
    rows: list[dict[str, str]], config: TransactionGeneratorConfig
) -> None:
    pattern_by_customer = {
        row["customer_id"]: row.get("customer_pattern", "")
        for row in rows
        if row["transaction_type"] == ORGANIC_TRANSACTION_TYPE
    }
    if not pattern_by_customer:
        raise ValueError("No organic transactions were generated.")

    pattern_counts = Counter(pattern_by_customer.values())
    labels = list(config.pattern_rates)
    total_customers = len(pattern_by_customer)
    remaining_count = total_customers
    expected_counts: dict[str, int] = {}
    for label in labels[:-1]:
        expected_counts[label] = round(total_customers * config.pattern_rates[label])
        remaining_count -= expected_counts[label]
    expected_counts[labels[-1]] = remaining_count

    for label, expected_count in expected_counts.items():
        if pattern_counts[label] != expected_count:
            raise ValueError(
                f"Transaction pattern count for {label} expected {expected_count}, "
                f"found {pattern_counts[label]}."
            )


def _validate_frequency_ratios(
    rows: list[dict[str, str]],
    customers: list[CustomerRecord],
    config: TransactionGeneratorConfig,
) -> None:
    organic_counts = Counter(
        row["customer_id"]
        for row in rows
        if row["transaction_type"] == ORGANIC_TRANSACTION_TYPE
    )
    counts_by_segment: dict[str, list[int]] = {}
    for customer in customers:
        counts_by_segment.setdefault(customer.payer_segment, []).append(
            organic_counts[customer.customer_id]
        )

    averages = {
        segment: sum(values) / len(values)
        for segment, values in counts_by_segment.items()
        if values
    }
    no_spend = config.payer_segments["no_spend"]
    any_spend = config.payer_segments["any_spend"]
    high_spend = config.payer_segments["high_spend"]
    any_vs_no = float(config.frequency_rules["any_vs_no_multiplier"])
    high_vs_any = float(config.frequency_rules["high_vs_any_multiplier"])
    tolerance = float(config.frequency_rules["frequency_ratio_tolerance"])

    _validate_ratio(
        "Any Spend to No Spend frequency",
        averages[any_spend] / averages[no_spend],
        any_vs_no,
        tolerance,
    )
    _validate_ratio(
        "High Spend to Any Spend frequency",
        averages[high_spend] / averages[any_spend],
        high_vs_any,
        tolerance,
    )


def _validate_ratio(
    label: str,
    actual: float,
    expected: float,
    tolerance: float,
) -> None:
    lower_bound = expected * (1 - tolerance)
    upper_bound = expected * (1 + tolerance)
    if not lower_bound <= actual <= upper_bound:
        raise ValueError(
            f"{label} expected near {expected:g}; found {actual:.2f}."
        )


def active_years_for_customer(customer: CustomerRecord) -> float:
    """Return active history length in years with one-day customers supported."""
    active_days = (customer.last_login_dt - customer.join_dt).days + 1
    return max(active_days / 365.25, 1 / 365.25)


def parse_utc_datetime(value: str) -> datetime:
    """Parse a UTC timestamp written by transaction_gen.py."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC_TZ)
