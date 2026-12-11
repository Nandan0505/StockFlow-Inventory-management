"""Inventory behavior and transaction integrity tests."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from stockflow.database import MAX_SQLITE_INTEGER, connect
from stockflow.seed_data import SAMPLE_PRODUCTS, seed_database
from stockflow.services import (
    DuplicateSKUError,
    InsufficientStockError,
    InventoryError,
    InventoryService,
    ProductNotFoundError,
)


@pytest.fixture
def inventory(tmp_path):
    return InventoryService(tmp_path / "inventory.sqlite3")


def test_product_catalog(inventory):
    product = inventory.add_product(" PAPER-01 ", "A4 Paper", "Office", 30000)
    other = inventory.add_product("PEN-01", "Pen", "Office", 1000)

    assert inventory.get_product(product.product_id) == product
    assert inventory.list_products() == [product, other]
    assert inventory.search_products("office") == [product, other]
    assert inventory.search_products("paper-01") == [product]
    assert inventory.search_products("a4 paper") == [product]
    assert inventory.search_products("%' OR 1=1 --") == []
    assert inventory.transaction_history(product.product_id) == []

    with pytest.raises(DuplicateSKUError):
        inventory.add_product("paper-01", "Duplicate", "Office", 1)
    with pytest.raises(DuplicateSKUError):
        inventory.update_product(other.product_id, sku="PAPER-01")
    updated = inventory.update_product(
        product.product_id, sku="PAPER-02", name="A3 Paper", category="Print",
        price_paise=0, reorder_level=3,
    )
    assert (updated.sku, updated.name, updated.category) == ("PAPER-02", "A3 Paper", "Print")
    assert (updated.price_paise, updated.reorder_level, updated.quantity) == (0, 3, 0)
    with pytest.raises(TypeError):
        inventory.update_product(product.product_id, quantity=20)


@pytest.mark.parametrize(
    "fields",
    [{"price_paise": -1}, {"price_paise": 1.5}, {"price_paise": True},
     {"opening_quantity": -1}, {"reorder_level": -1}],
)
def test_invalid_product_creation(inventory, fields):
    values = {"sku": "SKU", "name": "Item", "category": "Office", "price_paise": 100}
    with pytest.raises(InventoryError):
        inventory.add_product(**(values | fields))
    assert inventory.list_products() == []


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True])
def test_invalid_movement_quantities(inventory, quantity):
    product = inventory.add_product("SKU", "Item", "Office", 100, opening_quantity=5)
    for operation in (inventory.stock_in, inventory.stock_out):
        with pytest.raises(InventoryError):
            operation(product.product_id, quantity)
    assert inventory.get_product(product.product_id).quantity == 5
    assert len(inventory.transaction_history(product.product_id)) == 1


def test_movements_and_archive(inventory):
    product = inventory.add_product("SKU", "Item", "Office", 100, opening_quantity=5)
    product_id = product.product_id
    inventory.stock_in(product_id, 3, "Delivery")
    inventory.stock_out(product_id, 7, "Sale")
    with pytest.raises(InsufficientStockError):
        inventory.stock_out(product_id, 2)
    with pytest.raises(InventoryError):
        inventory.update_product(product_id, price_paise=-1)
    assert inventory.get_product(product_id).quantity == 1
    history = inventory.transaction_history(product_id)
    assert [(row.transaction_type, row.quantity, row.remarks) for row in history] == [
        ("IN", 5, "Opening stock"), ("IN", 3, "Delivery"), ("OUT", 7, "Sale")
    ]

    assert not inventory.archive_product(product_id).is_active
    assert inventory.archive_product(product_id).quantity == 1
    with pytest.raises(ProductNotFoundError):
        inventory.get_product(product_id)
    with pytest.raises(ProductNotFoundError):
        inventory.stock_in(product_id, 1)
    with pytest.raises(ProductNotFoundError):
        inventory.update_product(product_id, name="Other")
    with pytest.raises(DuplicateSKUError):
        inventory.add_product("SKU", "Other", "Office", 100)
    assert inventory.get_product(product_id, include_archived=True).quantity == 1
    assert inventory.search_products("sku") == []
    assert len(inventory.list_products(include_archived=True)) == 1
    assert inventory.transaction_history(product_id) == history


def test_inventory_metrics(inventory):
    low = inventory.add_product("LOW", "Low", "Office", 100, opening_quantity=2, reorder_level=2)
    empty = inventory.add_product("EMPTY", "Empty", "Office", 100, reorder_level=2)
    inventory.add_product("HIGH", "High", "Office", MAX_SQLITE_INTEGER, opening_quantity=3)
    archived = inventory.add_product("OLD", "Old", "Office", 100, opening_quantity=1, reorder_level=2)
    inventory.archive_product(archived.product_id)
    assert inventory.low_stock_products() == [low]
    assert inventory.out_of_stock_products() == [empty]
    assert inventory.total_inventory_valuation() == MAX_SQLITE_INTEGER * 3 + 200


def test_transaction_failure_rolls_back_stock_and_product_creation(inventory):
    product = inventory.add_product("SKU", "Item", "Office", 100, opening_quantity=5)
    with connect(inventory.db_path) as connection:
        connection.execute("""
            CREATE TRIGGER reject_movement BEFORE INSERT ON stock_transactions
            BEGIN SELECT RAISE(ABORT, 'forced failure'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="forced failure"):
        inventory.stock_out(product.product_id, 3)
    with pytest.raises(sqlite3.IntegrityError, match="forced failure"):
        inventory.add_product("OTHER", "Other", "Office", 100, opening_quantity=1)
    assert inventory.list_products() == [product]
    assert len(inventory.transaction_history(product.product_id)) == 1


def test_concurrent_stock_out_cannot_oversell(inventory):
    product = inventory.add_product("SKU", "Item", "Office", 100, opening_quantity=5)
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(inventory.stock_out, product.product_id, 4) for _ in range(2)]
        errors = [attempt.exception() for attempt in attempts]
    assert sum(error is None for error in errors) == 1
    assert sum(isinstance(error, InsufficientStockError) for error in errors) == 1
    assert inventory.get_product(product.product_id).quantity == 1
    assert len(inventory.transaction_history(product.product_id)) == 2


def test_seed_is_optional_and_idempotent(inventory):
    assert inventory.list_products() == []
    assert seed_database(inventory.db_path) == 15
    products = inventory.list_products()
    assert len(products) == len(SAMPLE_PRODUCTS) == 15
    assert len({product.category for product in products}) == 5

    product = next(product for product in products if product.quantity)
    history = inventory.transaction_history(product.product_id)
    assert [(row.transaction_type, row.quantity) for row in history] == [("IN", product.quantity)]
    inventory.archive_product(product.product_id)
    assert seed_database(inventory.db_path) == 0
    assert inventory.transaction_history(product.product_id) == history
    assert len(inventory.list_products(include_archived=True)) == 15
