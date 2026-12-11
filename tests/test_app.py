from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_home_page_starts_and_renders_title() -> None:
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert app.title[0].value == "StockFlow – Inventory Management System"
