"""Focused tests for the raw CSV-to-DuckDB loader."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import duckdb

from load_raw_to_duckdb import (
    LoaderError,
    load_assets,
    selected_assets,
    validate_inputs,
    validate_values,
)


CUSTOMER_COLUMNS = [
    "customer_id",
    "status",
    "membership",
    "subscription_history",
    "platform",
    "payer_segment",
    "join_dt",
    "last_login_dt",
    "last_update",
]


def write_customers(path: Path, customer_id: str = "12345678") -> None:
    """Write one valid customer source row."""
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(CUSTOMER_COLUMNS)
        writer.writerow(
            [
                customer_id,
                "Active",
                "Paid",
                "Ever Subscribed",
                "Web",
                "High Spend",
                "1/1/2024",
                "1/31/2024",
                "1/31/2024",
            ]
        )


class RawLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name) / "data"
        self.data_dir.mkdir()
        self.assets = selected_assets(["customers"])

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_rejects_header_drift_before_opening_database(self) -> None:
        (self.data_dir / "customers.csv").write_text(
            "customer_id,status\n12345678,Active\n", encoding="utf-8"
        )

        with self.assertRaisesRegex(LoaderError, "header mismatch"):
            validate_inputs(self.data_dir, self.assets)

    def test_dry_run_rejects_invalid_typed_value(self) -> None:
        write_customers(self.data_dir / "customers.csv", customer_id="not-an-id")
        validate_inputs(self.data_dir, self.assets)

        with self.assertRaisesRegex(LoaderError, "declared schema"):
            validate_values(self.data_dir, self.assets)

    def test_replacement_preserves_dependent_view(self) -> None:
        database_path = Path(self.temp_dir.name) / "demo.duckdb"
        connection = duckdb.connect(str(database_path))
        connection.execute("create table customers_raw (customer_id bigint)")
        connection.execute(
            "create view stg_customers as select customer_id from customers_raw"
        )
        connection.close()

        write_customers(self.data_dir / "customers.csv")
        validate_inputs(self.data_dir, self.assets)
        counts = load_assets(self.data_dir, database_path, self.assets)

        connection = duckdb.connect(str(database_path), read_only=True)
        try:
            rows = connection.execute("select * from stg_customers").fetchall()
            column_types = connection.execute(
                "select column_name, data_type "
                "from information_schema.columns "
                "where table_name = 'customers_raw' "
                "order by ordinal_position"
            ).fetchall()
        finally:
            connection.close()

        self.assertEqual(counts, {"customers": 1})
        self.assertEqual(rows, [(12345678,)])
        self.assertEqual(column_types[0], ("customer_id", "BIGINT"))


if __name__ == "__main__":
    unittest.main()
