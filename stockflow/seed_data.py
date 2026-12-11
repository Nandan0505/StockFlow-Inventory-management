"""Optional sample catalog for local development."""

from argparse import ArgumentParser
from pathlib import Path

from stockflow.database import DEFAULT_DB_PATH
from stockflow.services import DuplicateSKUError, InventoryService

# SKU, name, category, unit price in paise, opening units, reorder level.
SAMPLE_PRODUCTS = (
    ("SF-STA-001", "A5 ruled notebook", "Stationery", 8500, 42, 12),
    ("SF-STA-002", "Blue ballpoint pen pack", "Stationery", 12000, 6, 10),
    ("SF-STA-003", "White A4 copy paper ream", "Stationery", 32500, 19, 6),
    ("SF-PKG-001", "Small kraft shipping box", "Packaging", 2900, 65, 20),
    ("SF-PKG-002", "Clear packing tape roll", "Packaging", 7800, 8, 8),
    ("SF-PKG-003", "Padded mailer", "Packaging", 2200, 0, 15),
    ("SF-CLN-001", "Multipurpose cleaner 500 mL", "Cleaning", 14900, 18, 6),
    ("SF-CLN-002", "Microfiber cloth pack", "Cleaning", 15900, 13, 4),
    ("SF-CLN-003", "Dishwashing liquid 750 mL", "Cleaning", 12900, 4, 6),
    ("SF-PAN-001", "Assam tea bags, 25 count", "Pantry", 14500, 24, 8),
    ("SF-PAN-002", "Instant coffee 100 g", "Pantry", 29500, 10, 4),
    ("SF-PAN-003", "Jaggery powder 500 g", "Pantry", 9900, 0, 5),
    ("SF-ACC-001", "USB-C charging cable 1 m", "Accessories", 34900, 15, 5),
    ("SF-ACC-002", "AA alkaline battery pack", "Accessories", 18500, 16, 5),
    ("SF-ACC-003", "Reusable cotton tote bag", "Accessories", 17500, 20, 8),
)


def seed_database(db_path: str | Path = DEFAULT_DB_PATH) -> int:
    """Insert missing sample SKUs and return the number of new products."""
    inventory = InventoryService(db_path)
    added = 0
    for sku, name, category, price, opening_quantity, reorder_level in SAMPLE_PRODUCTS:
        try:
            inventory.add_product(
                sku, name, category, price,
                opening_quantity=opening_quantity,
                reorder_level=reorder_level,
            )
        except DuplicateSKUError:
            continue
        added += 1
    return added


def main() -> None:
    """Run the optional seed command."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()
    print(f"Added {seed_database(args.db_path)} sample products.")


if __name__ == "__main__":
    main()
