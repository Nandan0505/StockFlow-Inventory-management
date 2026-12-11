"""Schema, constraints, and database initialization tests."""

import sqlite3

import pytest

from stockflow.database import connect, initialize_database


def test_initialize_database_is_idempotent(tmp_path):
    path = tmp_path / "inventory.sqlite3"
    initialize_database(path)
    initialize_database(path)

    with connect(path) as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        tables = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        assert {row["name"] for row in tables} == {"products", "stock_transactions"}
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute(
                """
                INSERT INTO stock_transactions (product_id, transaction_type, quantity)
                VALUES (?, ?, ?)
                """,
                (999, "IN", 1),
            )


@pytest.mark.parametrize(
    ("price", "quantity", "reorder_level"),
    [(-1, 0, 0), (0, -1, 0), (0, 0, -1), (1.5, 0, 0)],
)
def test_schema_rejects_invalid_product_numbers(tmp_path, price, quantity, reorder_level):
    path = tmp_path / "inventory.sqlite3"
    initialize_database(path)
    with connect(path) as connection, pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO products (sku, name, category, price_paise, quantity, reorder_level)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("SKU", "Product", "Category", price, quantity, reorder_level),
        )
