"""Streamlit theme CSS."""

from __future__ import annotations

import streamlit as st


def apply_theme() -> None:
    st.markdown(
        """
        <style>
        .block-container {padding-top: 2rem; padding-bottom: 2rem;}
        [data-testid="stMetricValue"] {font-size: 1.7rem;}
        </style>
        """,
        unsafe_allow_html=True,
    )

