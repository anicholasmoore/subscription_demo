"""Validation rules for generated testing fixtures."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import date
from typing import Any


def validate_testing_assets(
    experiment_log: list[dict[str, str]],
    customers: list[dict[str, str]],
    config: dict[str, Any],
) -> None:
    """Validate all generated testing assets against their config."""
    settings = config["testing_generation"]
    _validate_experiment_log(experiment_log, customers, settings)


def _validate_experiment_log(
    rows: list[dict[str, str]],
    customers: list[dict[str, str]],
    settings: dict[str, Any],
) -> None:
    experiment_config = settings["experiment"]
    _validate_required_columns(rows, settings["columns"]["experiment_log"], "experiment_log")
    _validate_uuid_column(rows, "experiment_cust_uuid", "experiment_log")
    _validate_unique_column(rows, "customer_id", "experiment_log")

    customers_by_id = {row["customer_id"]: row for row in customers}
    test_start = _parse_iso_date(experiment_config["test_start"])
    test_end = _parse_iso_date(experiment_config["test_end"])
    if test_start > test_end:
        raise ValueError("experiment test_start must be on or before test_end.")

    eligible_customer_ids = {
        customer["customer_id"]
        for customer in customers
        if _customer_overlaps_window(customer, test_start, test_end)
    }
    eligible_arm = str(experiment_config["eligible_arm"])
    not_allowed_arm = str(experiment_config["not_allowed_arm"])
    target_subscribed_count = int(experiment_config["target_subscribed_count"])
    eligible_count = round(
        target_subscribed_count / float(experiment_config["eligible_conversion_rate"])
    )
    expected_arm_counts = {
        eligible_arm: eligible_count,
        not_allowed_arm: eligible_count
        * int(experiment_config["not_allowed_ratio_to_eligible"]),
    }
    actual_arm_counts = Counter(row["experiment_arm"] for row in rows)
    if actual_arm_counts != expected_arm_counts:
        raise ValueError(
            f"experiment_log arm counts expected {expected_arm_counts}; "
            f"found {dict(actual_arm_counts)}."
        )

    valid_arms = set(expected_arm_counts)
    subscribed_count = 0
    for row in rows:
        customer = customers_by_id.get(row["customer_id"])
        if customer is None:
            raise ValueError(f"Unknown experiment customer_id: {row['customer_id']}")
        if row["customer_id"] not in eligible_customer_ids:
            raise ValueError(f"Customer {row['customer_id']} was not eligible for the test.")
        if row["experiment_nm"] != experiment_config["experiment_nm"]:
            raise ValueError(f"Unexpected experiment_nm: {row['experiment_nm']}")
        if row["experiment_arm"] not in valid_arms:
            raise ValueError(f"Unexpected experiment_arm: {row['experiment_arm']}")

        customer_join_dt = _parse_output_date(customer["join_dt"], settings)
        customer_last_login_dt = _parse_output_date(customer["last_login_dt"], settings)
        if customer_join_dt is None or customer_last_login_dt is None:
            raise ValueError("Customer join and last-login dates cannot be NULL.")

        assigned_dt = _parse_output_date(row["assigned_dt"], settings)
        exposed_dt = _parse_output_date(row["exposed_dt"], settings)
        subscribed_dt = _parse_output_date(row["subscribed_dt"], settings)
        if assigned_dt is None:
            raise ValueError("experiment_log.assigned_dt cannot be NULL.")
        if not max(customer_join_dt, test_start) <= assigned_dt <= min(
            customer_last_login_dt, test_end
        ):
            raise ValueError(
                f"assigned_dt for customer {row['customer_id']} is outside eligibility dates."
            )
        if exposed_dt is not None:
            if not assigned_dt <= exposed_dt <= min(customer_last_login_dt, test_end):
                raise ValueError(
                    f"exposed_dt for customer {row['customer_id']} is outside valid dates."
                )
        if subscribed_dt is not None:
            subscribed_count += 1
            if row["experiment_arm"] != eligible_arm:
                raise ValueError("Only eligible experiment-arm customers can subscribe.")
            if exposed_dt is None:
                raise ValueError("Subscribed experiment customers must have exposed_dt.")
            if not exposed_dt <= subscribed_dt <= min(customer_last_login_dt, test_end):
                raise ValueError(
                    f"subscribed_dt for customer {row['customer_id']} is outside valid dates."
                )

    if subscribed_count != target_subscribed_count:
        raise ValueError(
            f"experiment_log expected {target_subscribed_count} subscribed rows; "
            f"found {subscribed_count}."
        )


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


def _customer_overlaps_window(
    customer: dict[str, str], test_start: date, test_end: date
) -> bool:
    join_dt = _parse_output_date(customer["join_dt"], {"null_value": "NULL"})
    last_login_dt = _parse_output_date(customer["last_login_dt"], {"null_value": "NULL"})
    if join_dt is None or last_login_dt is None:
        return False
    return join_dt <= test_end and last_login_dt >= test_start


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
