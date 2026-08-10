"""Validation rules for generated dimension reference assets."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from typing import Any


def validate_dimensions(
    dim_dates: list[dict[str, str]],
    dim_campaign: list[dict[str, str]],
    dim_product: list[dict[str, str]],
    dim_subscription: list[dict[str, str]],
    config: dict[str, Any],
) -> None:
    """Validate all generated dimension assets against their config."""
    settings = config["dim_generation"]
    validate_dim_dates(dim_dates, settings)
    _validate_dim_campaign(dim_campaign, settings)
    _validate_dim_product(dim_product, settings)
    _validate_dim_subscription(dim_subscription, settings)


def validate_dim_dates(
    rows: list[dict[str, str]], settings: dict[str, Any]
) -> None:
    """Validate the inclusive, contiguous calendar-date source asset."""
    _validate_required_columns(rows, settings["columns"]["dim_dates"], "dim_dates")
    dates_config = settings["dates"]
    start_date = _parse_iso_date(dates_config["start_date"])
    end_date = _parse_iso_date(dates_config["end_date"])
    expected_dates = [
        start_date + timedelta(days=offset)
        for offset in range((end_date - start_date).days + 1)
    ]
    actual_dates = [_parse_iso_date(row["date_day"]) for row in rows]

    if actual_dates != expected_dates:
        raise ValueError(
            "dim_dates must contain every configured date exactly once and in order."
        )


def _validate_dim_campaign(rows: list[dict[str, str]], settings: dict[str, Any]) -> None:
    campaign_config = settings["campaign"]
    _validate_required_columns(rows, settings["columns"]["dim_campaign"], "dim_campaign")
    if len(rows) != int(campaign_config["count"]):
        raise ValueError(
            f"dim_campaign expected {campaign_config['count']} rows; found {len(rows)}."
        )

    _validate_uuid_column(rows, "campaign_uuid", "dim_campaign")
    _validate_unique_column(rows, "campaign_cd", "dim_campaign")

    valid_types = set(campaign_config["type_counts"])
    actual_type_counts = Counter(row["type"] for row in rows)
    if set(actual_type_counts) - valid_types:
        raise ValueError(f"dim_campaign has unexpected campaign types: {actual_type_counts}")
    expected_type_counts = {
        campaign_type: int(count)
        for campaign_type, count in campaign_config["type_counts"].items()
    }
    if actual_type_counts != expected_type_counts:
        raise ValueError(
            f"dim_campaign type counts expected {expected_type_counts}; "
            f"found {dict(actual_type_counts)}."
        )

    start_min = _parse_iso_date(campaign_config["valid_start_min"])
    start_max = _parse_iso_date(campaign_config["valid_start_max"])
    duration_ranges = [
        (
            int(duration_config["min_days"]),
            int(duration_config["max_days"]),
        )
        for duration_config in campaign_config["duration_types"].values()
    ]

    for row in rows:
        campaign_type = row["type"]
        benefit_cycles = int(row["benefit_duration_cycles"])
        benefit_config = campaign_config["benefit_duration_cycles"][campaign_type]
        if not int(benefit_config["min"]) <= benefit_cycles <= int(benefit_config["max"]):
            raise ValueError(
                f"Invalid benefit_duration_cycles for campaign {row['campaign_cd']}."
            )

        discount_amt = Decimal(row["discount_amt"])
        discount_config = campaign_config["discount_amt"][campaign_type]
        min_discount = Decimal(str(discount_config["min"]))
        max_discount = Decimal(str(discount_config["max"]))
        increment = Decimal(str(discount_config["increment"]))
        if not min_discount <= discount_amt <= max_discount:
            raise ValueError(f"Invalid discount_amt for campaign {row['campaign_cd']}.")
        if (discount_amt - min_discount) % increment != 0:
            raise ValueError(
                f"discount_amt for campaign {row['campaign_cd']} must use "
                f"{increment} increments."
            )

        valid_start_dt = _parse_output_date(row["valid_start_dt"], settings)
        valid_end_dt = _parse_output_date(row["valid_end_dt"], settings)
        if valid_start_dt is None or valid_end_dt is None:
            raise ValueError("dim_campaign dates cannot be NULL.")
        if valid_start_dt > valid_end_dt:
            raise ValueError(f"Campaign {row['campaign_cd']} has invalid date ordering.")
        if not start_min <= valid_start_dt <= start_max:
            raise ValueError(
                f"Campaign {row['campaign_cd']} has valid_start_dt outside config range."
            )

        duration_days = (valid_end_dt - valid_start_dt).days + 1
        if not any(
            min_days <= duration_days <= max_days
            for min_days, max_days in duration_ranges
        ):
            raise ValueError(
                f"Campaign {row['campaign_cd']} duration does not match configured types."
            )


def _validate_dim_product(rows: list[dict[str, str]], settings: dict[str, Any]) -> None:
    product_config = settings["product"]
    null_value = settings["null_value"]
    _validate_required_columns(rows, settings["columns"]["dim_product"], "dim_product")
    if len(rows) != len(product_config["catalog"]):
        raise ValueError(
            f"dim_product expected {len(product_config['catalog'])} rows; found {len(rows)}."
        )

    _validate_uuid_column(rows, "product_uuid", "dim_product")
    _validate_unique_column(rows, "product_nm", "dim_product")

    valid_categories = set(product_config["categories"])
    valid_eligibility = set(product_config["subscription_discount_eligible"].values())
    eligible_value = product_config["subscription_discount_eligible"]["eligible"]
    not_eligible_value = product_config["subscription_discount_eligible"]["not_eligible"]
    gem_value_usd_rate = Decimal(str(product_config["gem_value_usd_reference_rate"]))
    target_gem_price_ratio = Decimal(str(product_config["target_gem_price_ratio_to_usd"]))
    gem_price_ratio_tolerance = Decimal(
        str(product_config["gem_price_ratio_tolerance"])
    )

    for row in rows:
        if row["product_category"] not in valid_categories:
            raise ValueError(f"Unexpected product category: {row['product_category']}")
        if row["is_subscription_discount_eligible"] not in valid_eligibility:
            raise ValueError(
                "is_subscription_discount_eligible must use configured Y/N values."
            )

        usd_price = _parse_optional_decimal(row["usd_price"], settings)
        gem_cost = _parse_optional_decimal(row["gem_cost"], settings)

        if row["product_category"] == "Gems":
            if row["gem_cost"] != null_value:
                raise ValueError("Gem bundle products cannot have gem_cost.")
            if usd_price is None or usd_price <= 0:
                raise ValueError("Gem bundle products must have a positive usd_price.")
            if row["is_subscription_discount_eligible"] != not_eligible_value:
                raise ValueError("Gem bundle products are not subscription-discount eligible.")
            continue

        if usd_price is None or gem_cost is None:
            raise ValueError("Non-gem products must include usd_price and gem_cost.")
        if usd_price <= 0 or gem_cost <= 0:
            raise ValueError("Product prices must be positive.")
        if row["is_subscription_discount_eligible"] != eligible_value:
            raise ValueError("Non-gem products must be subscription-discount eligible.")
        if gem_cost == Decimal("999999999") or usd_price == Decimal("999999999"):
            raise ValueError("Products must use NULL, not sentinel values.")

        gem_price_ratio = (gem_cost * gem_value_usd_rate) / usd_price
        if abs(gem_price_ratio - target_gem_price_ratio) > gem_price_ratio_tolerance:
            raise ValueError(
                f"Gem cost for {row['product_nm']} must be near the configured "
                "15% discount to direct USD price."
            )


def _validate_dim_subscription(
    rows: list[dict[str, str]], settings: dict[str, Any]
) -> None:
    _validate_required_columns(
        rows, settings["columns"]["dim_subscription"], "dim_subscription"
    )
    expected_programs = settings["subscription"]["programs"]
    if len(rows) != len(expected_programs):
        raise ValueError(
            f"dim_subscription expected {len(expected_programs)} rows; found {len(rows)}."
        )
    _validate_unique_column(rows, "subscription_version_id", "dim_subscription")

    expected_version_ids = list(range(1, len(expected_programs) + 1))
    actual_version_ids = [int(row["subscription_version_id"]) for row in rows]
    if actual_version_ids != expected_version_ids:
        raise ValueError(
            "dim_subscription.subscription_version_id must be sequential from 1."
        )

    subscription_id_by_program_tp: dict[str, str] = {}
    valid_program_tps = {str(program["program_tp"]) for program in expected_programs}
    valid_availability_phases = {
        str(program["availability_phase"]) for program in expected_programs
    }

    for row in rows:
        if row["program_tp"] not in valid_program_tps:
            raise ValueError(f"Unexpected program_tp: {row['program_tp']}")
        if row["availability_phase"] not in valid_availability_phases:
            raise ValueError(f"Unexpected availability_phase: {row['availability_phase']}")
        if not row["subscription_id"].isdigit() or int(row["subscription_id"]) <= 0:
            raise ValueError("dim_subscription.subscription_id must be positive.")

        existing_subscription_id = subscription_id_by_program_tp.setdefault(
            row["program_tp"], row["subscription_id"]
        )
        if row["subscription_id"] != existing_subscription_id:
            raise ValueError(
                "Each program_tp must keep one stable subscription_id across versions."
            )

        amount = Decimal(row["amt"])
        purchase_discount = Decimal(row["purchase_discount"])
        if amount <= 0:
            raise ValueError("Subscription amounts must be positive.")
        if not Decimal("0") <= purchase_discount <= Decimal("1"):
            raise ValueError("Subscription purchase_discount must be between 0 and 1.")

        start_dt = _parse_output_date(row["start_dt"], settings)
        end_dt = _parse_output_date(row["end_dt"], settings)
        if start_dt is None or end_dt is None:
            raise ValueError("dim_subscription dates cannot be NULL.")
        if start_dt > end_dt:
            raise ValueError(
                "Subscription version "
                f"{row['subscription_version_id']} has invalid dates."
            )

    experimental = [
        row
        for row in rows
        if row["program_tp"] == "dungeon_master"
        and row["availability_phase"] == "Experimental"
    ]
    all_user = [
        row
        for row in rows
        if row["program_tp"] == "dungeon_master"
        and row["availability_phase"] == "All Users"
    ]
    if len(experimental) != 1 or len(all_user) != 1:
        raise ValueError("dungeon_master must have one Experimental and one All Users row.")

    experimental_end = _parse_output_date(experimental[0]["end_dt"], settings)
    all_user_start = _parse_output_date(all_user[0]["start_dt"], settings)
    if experimental_end is None or all_user_start is None:
        raise ValueError("dungeon_master dates cannot be NULL.")
    if all_user_start != experimental_end + timedelta(days=1):
        raise ValueError("dungeon_master All Users phase must start after Experimental.")
    if experimental[0]["subscription_id"] != all_user[0]["subscription_id"]:
        raise ValueError("dungeon_master versions must share subscription_id.")


def _validate_required_columns(
    rows: list[dict[str, str]], required_columns: list[str], label: str
) -> None:
    if not rows:
        raise ValueError(f"{label} output is empty.")
    required = set(required_columns)
    for row in rows:
        missing_columns = required - set(row)
        if missing_columns:
            raise ValueError(f"{label} row is missing columns: {missing_columns}")


def _validate_uuid_column(rows: list[dict[str, str]], column: str, label: str) -> None:
    _validate_unique_column(rows, column, label)
    for row in rows:
        uuid.UUID(row[column])


def _validate_unique_column(rows: list[dict[str, str]], column: str, label: str) -> None:
    values = [row[column] for row in rows]
    if len(values) != len(set(values)):
        raise ValueError(f"{label}.{column} values must be unique.")


def _parse_optional_decimal(value: str, settings: dict[str, Any]) -> Decimal | None:
    if value == settings["null_value"]:
        return None
    parsed_value = Decimal(value)
    if parsed_value == Decimal("999999999"):
        raise ValueError("Use NULL instead of sentinel price values.")
    return parsed_value


def _parse_output_date(value: str, settings: dict[str, Any]) -> date | None:
    if value == settings["null_value"]:
        return None
    if value == "999999999":
        raise ValueError("Use NULL instead of sentinel date values.")
    if "-" in value:
        return _parse_iso_date(value)
    month, day, year = (int(part) for part in value.split("/"))
    return date(year, month, day)


def _parse_iso_date(value: str) -> date:
    return date.fromisoformat(str(value))
