# StockFlow – Inventory Management System

StockFlow is an inventory management application for small businesses. The
project aims to help teams manage products, record stock movements, identify
low-stock products, visualize inventory metrics, and generate reports.

The Streamlit landing page is available. Phase 2 adds the SQLite backend,
optional sample data, and automated database and service tests.

## Technology stack

- Python 3.12 for application code
- Streamlit for the user interface
- SQLite for local storage through Python's standard-library `sqlite3` module
- Pandas for data analysis and reporting
- Plotly for interactive charts
- Pytest for automated tests
- Git and GitHub for version control and collaboration

## Local setup

From the repository root, create and activate a virtual environment.

```sh
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, use `py -m venv .venv` and
`.venv\Scripts\Activate.ps1`. On Debian or Ubuntu, install the matching
`python3-venv` package if Python reports that `ensurepip` is unavailable.

Install dependencies and start the app.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open `http://localhost:8501` in your browser. Press Ctrl+C to stop the server.

## Run tests

```sh
python -m pytest
```

Backend tests create isolated SQLite files in pytest temporary directories.

## Database design

Creating an `InventoryService` automatically initializes `stockflow.sqlite3`
at the repository root. Pass a file path to use a separate database. The
schema uses SQLite 3.37 or newer for strict tables.

| Table | Columns and constraints |
| --- | --- |
| `products` | `product_id` primary key, unique `sku`, `name`, `category`, integer `price_paise`, integer `quantity`, integer `reorder_level`, UTC `created_at`, and `is_active` restricted to 0 or 1. Prices and stock counts are nonnegative. |
| `stock_transactions` | `transaction_id` primary key, `product_id` foreign key, `transaction_type` restricted to `IN` or `OUT`, positive integer `quantity`, `remarks`, and UTC `created_at`. |

Each connection enforces foreign keys. Stock movements update the product
balance and insert a history row in one write transaction. Adding a product
with positive opening stock records an opening `IN` movement. Archiving
keeps the product, its SKU, and its transaction history.

## Backend API

Import `InventoryService` from `stockflow.services`.

| Methods | Behavior |
| --- | --- |
| `add_product`, `get_product`, `list_products`, `search_products` | Create and retrieve products. Search matches literal substrings of SKU, name, and category. Retrieval supports `include_archived=True`. |
| `update_product`, `archive_product` | Edit catalog fields or mark a product inactive. Stock quantities change through stock movements. |
| `stock_in`, `stock_out`, `transaction_history` | Record stock movements and read history in transaction order. History includes archived products. Stock-out enforces the available balance. |
| `low_stock_products`, `out_of_stock_products`, `total_inventory_valuation` | Use active products. Low stock is a positive quantity at or below the reorder level. Out of stock is zero. Valuation sums quantity × unit price and returns integer paise. |

SKUs are trimmed and compared using SQLite's ASCII case-insensitive
collation. Domain validation errors inherit from `InventoryError`.
The Streamlit landing page does not yet expose the backend operations.

## Optional sample data

```sh
python -m stockflow.seed_data
```

This command creates 15 sample products across five categories in the default
database. Use `--db-path path/to/demo.sqlite3` to seed a separate database.
Reruns skip existing sample SKUs, including archived products.

## Project layout

- `app.py` is the Streamlit entry point.
- `stockflow/` contains the home page, database schema, inventory services, and sample-data command.
- `tests/` contains application, schema, and inventory service tests.
- `requirements.txt` lists the application and test dependencies.
