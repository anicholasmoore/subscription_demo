"""Load generated subscription-demo CSV assets into DuckDB raw tables.

The default paths are resolved from this file, so the command can be run from
any working directory. Loads replace the eight dbt source tables together in a
single transaction; ``--dry-run`` performs the same full-file type validation
without opening or changing the target database.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = PROJECT_DIR / "data"
DEFAULT_DATABASE = PROJECT_DIR / "sub_demo_db.duckdb"
NULL_SENTINEL = "NULL"


class LoaderError(RuntimeError):
    """Raised when the raw inputs cannot be validated or loaded safely."""


@dataclass(frozen=True)
class RawAsset:
    """One generated CSV and its stable DuckDB raw-table contract."""

    name: str
    filename: str
    table_name: str
    columns: tuple[tuple[str, str], ...]


RAW_ASSETS = (
    RawAsset(
        "customers",
        "customers.csv",
        "customers_raw",
        (
            ("customer_id", "BIGINT"),
            ("status", "VARCHAR"),
            ("membership", "VARCHAR"),
            ("subscription_history", "VARCHAR"),
            ("platform", "VARCHAR"),
            ("payer_segment", "VARCHAR"),
            ("join_dt", "DATE"),
            ("last_login_dt", "DATE"),
            ("last_update", "DATE"),
        ),
    ),
    RawAsset(
        "dim_campaign",
        "dim_campaign.csv",
        "dim_campaign_raw",
        (
            ("campaign_uuid", "VARCHAR"),
            ("campaign_cd", "VARCHAR"),
            ("campaign_nm", "VARCHAR"),
            ("type", "VARCHAR"),
            ("benefit_duration_cycles", "BIGINT"),
            ("discount_amt", "DECIMAL(18, 2)"),
            ("valid_start_dt", "DATE"),
            ("valid_end_dt", "DATE"),
        ),
    ),
    RawAsset(
        "dim_dates",
        "dim_dates.csv",
        "dim_dates_raw",
        (("date_day", "DATE"),),
    ),
    RawAsset(
        "dim_product",
        "dim_product.csv",
        "dim_product_raw",
        (
            ("product_uuid", "VARCHAR"),
            ("product_nm", "VARCHAR"),
            ("product_category", "VARCHAR"),
            ("is_subscription_discount_eligible", "VARCHAR"),
            ("usd_price", "DECIMAL(18, 2)"),
            ("gem_cost", "VARCHAR"),
        ),
    ),
    RawAsset(
        "dim_subscription",
        "dim_subscription.csv",
        "dim_subscription_raw",
        (
            ("subscription_version_id", "BIGINT"),
            ("subscription_id", "BIGINT"),
            ("program_tp", "VARCHAR"),
            ("availability_phase", "VARCHAR"),
            ("amt", "DECIMAL(18, 2)"),
            ("purchase_discount", "DECIMAL(9, 4)"),
            ("start_dt", "DATE"),
            ("end_dt", "DATE"),
        ),
    ),
    RawAsset(
        "experiment_log",
        "experiment_log.csv",
        "experiment_log_raw",
        (
            ("experiment_cust_uuid", "VARCHAR"),
            ("experiment_nm", "VARCHAR"),
            ("experiment_arm", "VARCHAR"),
            ("customer_id", "BIGINT"),
            ("assigned_dt", "DATE"),
            ("exposed_dt", "VARCHAR"),
            ("subscribed_dt", "VARCHAR"),
        ),
    ),
    RawAsset(
        "subscriber_events",
        "subscriber_events.csv",
        "subscriber_events_raw",
        (
            ("event_id", "VARCHAR"),
            ("subscriber_id", "VARCHAR"),
            ("customer_id", "BIGINT"),
            ("event_seq", "BIGINT"),
            ("friction_tp", "VARCHAR"),
            ("event_nm", "VARCHAR"),
            ("event_dt", "TIMESTAMPTZ"),
            ("insert_dt", "TIMESTAMPTZ"),
            ("renewal_dt", "TIMESTAMPTZ"),
            ("subscription_id", "BIGINT"),
            ("pending_subscription_id", "BIGINT"),
            ("gross_payment_amt", "DECIMAL(18, 2)"),
            ("discount_amt", "DECIMAL(18, 2)"),
            ("net_payment_amt", "DECIMAL(18, 2)"),
            ("active_campaign_id", "VARCHAR"),
            ("pending_campaign_cd", "VARCHAR"),
            ("subscription_status", "VARCHAR"),
        ),
    ),
    RawAsset(
        "transactions",
        "transactions.csv",
        "transactions_raw",
        (
            ("transaction_id", "VARCHAR"),
            ("customer_id", "BIGINT"),
            ("platform", "VARCHAR"),
            ("subscription_status", "VARCHAR"),
            ("product_uuid", "VARCHAR"),
            ("transaction_type", "VARCHAR"),
            ("source_event_id", "VARCHAR"),
            ("transaction_description", "VARCHAR"),
            ("currency_type", "VARCHAR"),
            ("raw_cost_value", "DECIMAL(18, 2)"),
            ("discount_amount", "DECIMAL(18, 2)"),
            ("final_charge_amount", "DECIMAL(18, 2)"),
            ("order_dttm", "TIMESTAMPTZ"),
            ("insert_dttm", "TIMESTAMPTZ"),
        ),
    ),
)

ASSET_NAMES = tuple(asset.name for asset in RAW_ASSETS)
DATE_FORMATS = {
    ("customers", "join_dt"): "%m/%d/%Y",
    ("customers", "last_login_dt"): "%m/%d/%Y",
    ("customers", "last_update"): "%m/%d/%Y",
}
DEFAULT_DATE_FORMAT = "%Y-%m-%d"


def quote_identifier(value: str) -> str:
    """Quote a known SQL identifier."""
    return '"' + value.replace('"', '""') + '"'


def selected_assets(only: Sequence[str] | None = None) -> tuple[RawAsset, ...]:
    """Return assets in manifest order, optionally filtered by logical name."""
    if not only:
        return RAW_ASSETS
    requested = set(only)
    unknown = requested.difference(ASSET_NAMES)
    if unknown:
        raise LoaderError(f"Unknown raw asset(s): {', '.join(sorted(unknown))}")
    return tuple(asset for asset in RAW_ASSETS if asset.name in requested)


def validate_inputs(data_dir: Path, assets: Sequence[RawAsset]) -> None:
    """Require every selected CSV to exist and have the exact expected header."""
    if not data_dir.exists():
        raise LoaderError(f"Data directory does not exist: {data_dir}")
    if not data_dir.is_dir():
        raise LoaderError(f"Data path is not a directory: {data_dir}")

    problems: list[str] = []
    for asset in assets:
        csv_path = data_dir / asset.filename
        if not csv_path.is_file():
            problems.append(f"missing {asset.filename}")
            continue

        try:
            with csv_path.open("r", newline="", encoding="utf-8-sig") as csv_file:
                actual_header = next(csv.reader(csv_file), None)
        except (OSError, UnicodeError, csv.Error) as exc:
            problems.append(f"cannot read {asset.filename}: {exc}")
            continue

        expected_header = [column for column, _data_type in asset.columns]
        if actual_header != expected_header:
            actual_display = ", ".join(actual_header or []) or "<empty file>"
            problems.append(
                f"{asset.filename} header mismatch; expected "
                f"[{', '.join(expected_header)}], found [{actual_display}]"
            )

    if problems:
        raise LoaderError("Raw CSV validation failed:\n- " + "\n- ".join(problems))


def typed_select_sql(asset: RawAsset) -> str:
    """Build the strict, explicit CSV-to-table projection for one asset."""
    projections = []
    for column_name, data_type in asset.columns:
        identifier = quote_identifier(column_name)
        normalized = f"nullif(nullif({identifier}, ''), '{NULL_SENTINEL}')"
        if data_type == "DATE":
            date_format = DATE_FORMATS.get(
                (asset.name, column_name), DEFAULT_DATE_FORMAT
            )
            typed_value = f"cast(strptime({normalized}, '{date_format}') as DATE)"
        else:
            typed_value = f"cast({normalized} as {data_type})"
        projections.append(f"{typed_value} as {identifier}")
    projection_sql = ",\n        ".join(projections)
    return (
        "select\n"
        f"        {projection_sql}\n"
        "from read_csv(?, header = true, all_varchar = true, nullstr = '')"
    )


def validation_sql(asset: RawAsset) -> str:
    """Force DuckDB to parse every typed value without materializing a table."""
    non_null_counts = ",\n        ".join(
        f"count({quote_identifier(column_name)})"
        for column_name, _data_type in asset.columns
    )
    return (
        "select\n"
        "        count(*) as row_count,\n"
        f"        {non_null_counts}\n"
        "from (\n"
        f"{typed_select_sql(asset)}\n"
        ") as typed_csv"
    )


def import_duckdb() -> Any:
    """Import DuckDB with an actionable dependency error."""
    try:
        import duckdb
    except ModuleNotFoundError as exc:
        raise LoaderError(
            "The 'duckdb' package is required. Install the repository "
            "requirements before running this loader."
        ) from exc
    return duckdb


def validate_values(data_dir: Path, assets: Sequence[RawAsset]) -> dict[str, int]:
    """Fully scan selected CSVs and validate every value against its schema."""
    duckdb = import_duckdb()
    connection = duckdb.connect(":memory:")
    row_counts: dict[str, int] = {}
    try:
        for asset in assets:
            csv_path = (data_dir / asset.filename).resolve()
            try:
                result = connection.execute(
                    validation_sql(asset), [str(csv_path)]
                ).fetchone()
            except duckdb.Error as exc:
                raise LoaderError(
                    f"{asset.filename} contains a value that does not match the "
                    f"declared schema for {asset.table_name}: {exc}"
                ) from exc
            row_counts[asset.name] = int(result[0])
    finally:
        connection.close()
    return row_counts


def load_assets(
    data_dir: Path,
    database_path: Path,
    assets: Sequence[RawAsset],
) -> dict[str, int]:
    """Atomically replace selected raw tables and return their row counts."""
    duckdb = import_duckdb()
    if database_path.exists() and not database_path.is_file():
        raise LoaderError(f"Database path is not a file: {database_path}")
    try:
        database_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise LoaderError(
            f"Cannot create the database directory {database_path.parent}: {exc}"
        ) from exc

    try:
        connection = duckdb.connect(str(database_path))
    except duckdb.Error as exc:
        raise LoaderError(f"Cannot open DuckDB database {database_path}: {exc}") from exc

    row_counts: dict[str, int] = {}
    try:
        connection.execute("begin transaction")
        for asset in assets:
            csv_path = (data_dir / asset.filename).resolve()
            table_name = quote_identifier(asset.table_name)
            try:
                connection.execute(
                    f"create or replace table {table_name} as\n"
                    f"{typed_select_sql(asset)}",
                    [str(csv_path)],
                )
                row_counts[asset.name] = int(
                    connection.execute(
                        f"select count(*) from {table_name}"
                    ).fetchone()[0]
                )
            except duckdb.Error as exc:
                raise LoaderError(
                    f"Could not replace {asset.table_name} from "
                    f"{asset.filename}: {exc}"
                ) from exc
        connection.execute("commit")
    except Exception:
        try:
            connection.execute("rollback")
        except duckdb.Error:
            pass
        raise
    finally:
        connection.close()
    return row_counts


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the raw-loader CLI."""
    parser = argparse.ArgumentParser(
        description=(
            "Replace generated DuckDB raw tables using explicit CSV schemas. "
            "Defaults are relative to this script, not the current directory."
        )
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Generated CSV directory (default: <project>/data).",
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE,
        help=(
            "DuckDB database to create or update "
            "(default: <project>/sub_demo_db.duckdb)."
        ),
    )
    parser.add_argument(
        "--only",
        nargs="+",
        choices=ASSET_NAMES,
        metavar="ASSET",
        help="Load only these assets; by default all eight are loaded.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate headers and every typed value without changing DuckDB.",
    )
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> dict[str, int]:
    """Execute validation and, unless requested otherwise, the atomic load."""
    data_dir = args.data_dir.expanduser().resolve()
    database_path = args.database.expanduser().resolve()
    assets = selected_assets(args.only)
    validate_inputs(data_dir, assets)

    if args.dry_run:
        row_counts = validate_values(data_dir, assets)
        action = "Validated"
    else:
        row_counts = load_assets(data_dir, database_path, assets)
        action = "Loaded"

    for asset in assets:
        print(
            f"{action} {row_counts[asset.name]:,} rows: "
            f"{asset.filename} -> {asset.table_name}"
        )
    if args.dry_run:
        print("Dry run complete; the DuckDB database was not changed.")
    else:
        print(f"Raw-table replacement committed: {database_path}")
    return row_counts


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point with concise, friendly errors."""
    try:
        run(parse_args(argv))
    except (LoaderError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
