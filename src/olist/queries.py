"""Runs the SQL files in sql/ and returns pandas DataFrames."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from .db import SQL_DIR

# name -> (file, default parameters)
QUERIES: dict[str, tuple[str, dict[str, object]]] = {
    "delay_vs_satisfaction": ("02_delay_vs_satisfaction.sql", {}),
    "seller_scorecard": ("03_seller_scorecard.sql", {"min_orders": 30}),
    "category_state_hotspots": ("04_category_state_hotspots.sql", {"min_orders": 100}),
    "cohort_retention": ("05_cohort_retention.sql", {"min_cohort_size": 500}),
    "rfm_segments": ("06_rfm_segments.sql", {}),
    "monthly_trend": ("07_monthly_trend.sql", {"min_orders": 500}),
}


def run_query(conn: sqlite3.Connection, name: str, **params: object) -> pd.DataFrame:
    """Runs a named query, overriding any of its default parameters."""
    file, defaults = QUERIES[name]
    sql = (Path(SQL_DIR) / file).read_text()
    return pd.read_sql_query(sql, conn, params={**defaults, **params})


def analysis_frame(conn: sqlite3.Connection) -> pd.DataFrame:
    """Order-level rows for the analysable population (delivered, dated, reviewed)."""
    return pd.read_sql_query("SELECT * FROM order_facts WHERE analyzable = 1", conn)
