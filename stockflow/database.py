"""SQLite connections, transaction boundaries, and schema initialization."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "stockflow.sqlite3"
MAX_SQLITE_INTEGER = 2**63 - 1


@contextmanager
def connect(db_path: str | Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Open and close a connection with foreign-key enforcement enabled."""
    with closing(sqlite3.connect(db_path, isolation_level=None)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


@contextmanager
def write_transaction(db_path: str | Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Acquire the write lock before reading stock and commit all changes together."""
    with connect(db_path) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        yield connection


def initialize_database(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Create the inventory schema if it does not exist."""
    with write_transaction(db_path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS products (
                product_id INTEGER PRIMARY KEY,
                sku TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK (length(trim(sku)) > 0),
                name TEXT NOT NULL CHECK (length(trim(name)) > 0),
                category TEXT NOT NULL CHECK (length(trim(category)) > 0),
                price_paise INTEGER NOT NULL CHECK (price_paise >= 0),
                quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
                reorder_level INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
            ) STRICT
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS stock_transactions (
                transaction_id INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
                transaction_type TEXT NOT NULL CHECK (transaction_type IN ('IN', 'OUT')),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                remarks TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) STRICT
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS stock_transactions_product_idx
            ON stock_transactions (product_id, transaction_id)
        """)
