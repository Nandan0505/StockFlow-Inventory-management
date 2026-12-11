"""Streamlit home page."""

import streamlit as st

TITLE = "StockFlow – Inventory Management System"


def render_home() -> None:
    st.set_page_config(page_title=TITLE)
    st.title(TITLE)
    st.write("Manage products, track stock movements, and monitor inventory.")
