"""Product catalog, stock movements, and inventory queries."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Never

from stockflow.database import (
    DEFAULT_DB_PATH,
    MAX_SQLITE_INTEGER,
    connect,
    initialize_database,
    write_transaction,
)

TransactionType = Literal["IN", "OUT"]


class InventoryError(ValueError):
    """An inventory operation could not satisfy a business rule."""


class DuplicateSKUError(InventoryError):
    """A product already owns the requested SKU."""


class ProductNotFoundError(InventoryError):
    """The product does not exist or is unavailable for this operation."""


class InsufficientStockError(InventoryError):
    """The requested stock-out exceeds the on-hand quantity."""


@dataclass(frozen=True)
class Product:
    """Current product and inventory details."""

    product_id: int
    sku: str
    name: str
    category: str
    price_paise: int
    quantity: int
    reorder_level: int
    created_at: str
    is_active: bool


@dataclass(frozen=True)
class StockTransaction:
    """A recorded stock movement."""

    transaction_id: int
    product_id: int
    transaction_type: TransactionType
    quantity: int
    remarks: str
    created_at: str


def _required_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InventoryError(f"{field} must be non-empty text.")
    return value.strip()


def _integer(value: int, field: str, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= MAX_SQLITE_INTEGER:
        raise InventoryError(f"{field} must be an integer from {minimum} to {MAX_SQLITE_INTEGER}.")
    return value


def _product(row: sqlite3.Row) -> Product:
    values = dict(row)
    values["is_active"] = bool(values["is_active"])
    return Product(**values)


def _require_product(
    connection: sqlite3.Connection, product_id: int, *, include_archived: bool = False
) -> sqlite3.Row:
    row = connection.execute(
        "SELECT * FROM products WHERE product_id = ? AND (is_active = 1 OR ?)",
        (_integer(product_id, "product_id", 1), include_archived),
    ).fetchone()
    if row is None:
        raise ProductNotFoundError(f"Product {product_id} is unavailable.")
    return row


def _translate_integrity_error(error: sqlite3.IntegrityError) -> Never:
    if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
        raise DuplicateSKUError("A product already uses this SKU.") from error
    raise error


def _record_movement(
    connection: sqlite3.Connection,
    product_id: int,
    transaction_type: TransactionType,
    quantity: int,
    remarks: str,
) -> StockTransaction:
    current = _require_product(connection, product_id)["quantity"]
    new_quantity = current + quantity if transaction_type == "IN" else current - quantity
    if new_quantity < 0:
        raise InsufficientStockError(f"Only {current} units are available.")
    _integer(new_quantity, "resulting quantity")
    connection.execute(
        "UPDATE products SET quantity = ? WHERE product_id = ?", (new_quantity, product_id)
    )
    row = connection.execute(
        """
        INSERT INTO stock_transactions (product_id, transaction_type, quantity, remarks)
        VALUES (?, ?, ?, ?) RETURNING *
        """,
        (product_id, transaction_type, quantity, remarks),
    ).fetchone()
    return StockTransaction(**dict(row))


class InventoryService:
    """Initialize a SQLite database and expose inventory operations."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        initialize_database(db_path)

    def add_product(
        self,
        sku: str,
        name: str,
        category: str,
        price_paise: int,
        *,
        opening_quantity: int = 0,
        reorder_level: int = 0,
    ) -> Product:
        """Add a product and record positive opening stock in the same transaction."""
        fields = (
            _required_text(sku, "SKU"),
            _required_text(name, "name"),
            _required_text(category, "category"),
            _integer(price_paise, "price_paise"),
            _integer(reorder_level, "reorder_level"),
        )
        _integer(opening_quantity, "opening_quantity")
        try:
            with write_transaction(self.db_path) as connection:
                product_id = connection.execute(
                    """
                    INSERT INTO products (sku, name, category, price_paise, reorder_level)
                    VALUES (?, ?, ?, ?, ?) RETURNING product_id
                    """,
                    fields,
                ).fetchone()["product_id"]
                if opening_quantity:
                    _record_movement(connection, product_id, "IN", opening_quantity, "Opening stock")
                return _product(_require_product(connection, product_id))
        except sqlite3.IntegrityError as error:
            _translate_integrity_error(error)

    def get_product(self, product_id: int, *, include_archived: bool = False) -> Product:
        """Retrieve a product by ID, optionally including archived products."""
        with connect(self.db_path) as connection:
            return _product(_require_product(connection, product_id, include_archived=include_archived))

    def list_products(self, *, include_archived: bool = False) -> list[Product]:
        """Return products ordered by name and ID."""
        return self.search_products("", include_archived=include_archived)

    def search_products(self, query: str, *, include_archived: bool = False) -> list[Product]:
        """Find a literal substring in SKU, name, or category."""
        needle = query.strip()
        with connect(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT * FROM products
                WHERE (is_active = 1 OR ?)
                  AND (instr(lower(sku), lower(?)) OR instr(lower(name), lower(?))
                       OR instr(lower(category), lower(?)))
                ORDER BY name COLLATE NOCASE, product_id
                """,
                (include_archived, needle, needle, needle),
            )
            return [_product(row) for row in rows]

    def update_product(
        self,
        product_id: int,
        *,
        sku: str | None = None,
        name: str | None = None,
        category: str | None = None,
        price_paise: int | None = None,
        reorder_level: int | None = None,
    ) -> Product:
        """Update supplied catalog fields on an active product."""
        fields = (
            _required_text(sku, "SKU") if sku is not None else None,
            _required_text(name, "name") if name is not None else None,
            _required_text(category, "category") if category is not None else None,
            _integer(price_paise, "price_paise") if price_paise is not None else None,
            _integer(reorder_level, "reorder_level") if reorder_level is not None else None,
            _integer(product_id, "product_id", 1),
        )
        try:
            with write_transaction(self.db_path) as connection:
                row = connection.execute(
                    """
                    UPDATE products SET sku = coalesce(?, sku), name = coalesce(?, name),
                        category = coalesce(?, category), price_paise = coalesce(?, price_paise),
                        reorder_level = coalesce(?, reorder_level)
                    WHERE product_id = ? AND is_active = 1 RETURNING *
                    """,
                    fields,
                ).fetchone()
                if row is None:
                    raise ProductNotFoundError(f"Product {product_id} is unavailable.")
                return _product(row)
        except sqlite3.IntegrityError as error:
            _translate_integrity_error(error)

    def archive_product(self, product_id: int) -> Product:
        """Mark the product inactive while retaining stock and movement history."""
        with write_transaction(self.db_path) as connection:
            row = connection.execute(
                "UPDATE products SET is_active = 0 WHERE product_id = ? RETURNING *",
                (_integer(product_id, "product_id", 1),),
            ).fetchone()
            if row is None:
                raise ProductNotFoundError(f"Product {product_id} is unavailable.")
            return _product(row)

    def stock_in(self, product_id: int, quantity: int, remarks: str = "") -> StockTransaction:
        """Add a positive number of units and record the movement."""
        return self._move_stock(product_id, "IN", quantity, remarks)

    def stock_out(self, product_id: int, quantity: int, remarks: str = "") -> StockTransaction:
        """Remove available units and record the movement."""
        return self._move_stock(product_id, "OUT", quantity, remarks)

    def _move_stock(
        self, product_id: int, transaction_type: TransactionType, quantity: int, remarks: str
    ) -> StockTransaction:
        _integer(quantity, "transaction quantity", 1)
        if not isinstance(remarks, str):
            raise InventoryError("Remarks must be text.")
        with write_transaction(self.db_path) as connection:
            return _record_movement(connection, product_id, transaction_type, quantity, remarks)

    def transaction_history(self, product_id: int) -> list[StockTransaction]:
        """Return movements oldest first, including for archived products."""
        with connect(self.db_path) as connection:
            _require_product(connection, product_id, include_archived=True)
            rows = connection.execute(
                "SELECT * FROM stock_transactions WHERE product_id = ? ORDER BY transaction_id",
                (product_id,),
            )
            return [StockTransaction(**dict(row)) for row in rows]

    def low_stock_products(self) -> list[Product]:
        """Return active products with positive stock at or below their reorder level."""
        with connect(self.db_path) as connection:
            rows = connection.execute("""
                SELECT * FROM products
                WHERE is_active = 1 AND quantity > 0 AND quantity <= reorder_level
                ORDER BY quantity, product_id
            """)
            return [_product(row) for row in rows]

    def out_of_stock_products(self) -> list[Product]:
        """Return active products with zero stock."""
        with connect(self.db_path) as connection:
            rows = connection.execute("""
                SELECT * FROM products WHERE is_active = 1 AND quantity = 0 ORDER BY product_id
            """)
            return [_product(row) for row in rows]

    def total_inventory_valuation(self) -> int:
        """Return active inventory value in paise using exact integer arithmetic."""
        with connect(self.db_path) as connection:
            rows = connection.execute("SELECT price_paise, quantity FROM products WHERE is_active = 1")
            return sum(row["price_paise"] * row["quantity"] for row in rows)
