"""Loads the raw Olist CSVs into a typed SQLite database, validating them on the way in.

The loader is deliberately strict about *structure* (row counts, key uniqueness, score domain,
parseable timestamps) and merely *reports* known data-quality quirks (orders marked delivered
without a delivery date, carrier pickup before purchase, ...), because those are findings, not bugs.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = REPO_ROOT / "sql"

RAW_FILES = {
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
}

# Row counts of the official Kaggle release. A mismatch means a truncated or modified download.
EXPECTED_ROWS = {
    "customers": 99_441,
    "sellers": 3_095,
    "products": 32_951,
    "category_translation": 71,
    "orders": 99_441,
    "order_items": 112_650,
    "order_payments": 103_886,
    "order_reviews": 99_224,
}

TS_FORMAT = "%Y-%m-%d %H:%M:%S"
LOAD_ORDER = [
    "customers",
    "sellers",
    "category_translation",
    "products",
    "orders",
    "order_items",
    "order_payments",
    "order_reviews",
]


class DataValidationError(RuntimeError):
    """Raised when the raw data violates a structural expectation."""


def _read(raw_dir: Path, table: str) -> pd.DataFrame:
    path = raw_dir / RAW_FILES[table]
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path.name} in {raw_dir}. Download the dataset from "
            "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (see data/README.md)."
        )
    # Everything is read as text first so ids/zip codes keep their exact form (leading zeros).
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8-sig")


def _ts(series: pd.Series, column: str) -> pd.Series:
    """Parses timestamps strictly (unparseable values raise) and renders them as ISO text."""
    parsed = pd.to_datetime(series, format=TS_FORMAT, errors="coerce")
    bad = series.notna() & parsed.isna()
    if bad.any():
        raise DataValidationError(f"{column}: {int(bad.sum())} unparseable timestamps, e.g. {series[bad].iloc[0]!r}")
    return parsed.dt.strftime(TS_FORMAT).astype(object).where(parsed.notna(), None)


def _num(series: pd.Series, column: str) -> pd.Series:
    out = pd.to_numeric(series, errors="coerce")
    bad = series.notna() & out.isna()
    if bad.any():
        raise DataValidationError(f"{column}: {int(bad.sum())} non-numeric values, e.g. {series[bad].iloc[0]!r}")
    return out


def load_frames(raw_dir: Path) -> dict[str, pd.DataFrame]:
    """Reads and type-converts every table into the shape of the SQLite schema."""
    raw = {t: _read(raw_dir, t) for t in RAW_FILES}

    customers = raw["customers"].rename(
        columns={"customer_zip_code_prefix": "zip_prefix", "customer_city": "city", "customer_state": "state"}
    )
    sellers = raw["sellers"].rename(
        columns={"seller_zip_code_prefix": "zip_prefix", "seller_city": "city", "seller_state": "state"}
    )
    translation = raw["category_translation"].rename(
        columns={"product_category_name": "category_pt", "product_category_name_english": "category_en"}
    )

    p = raw["products"]
    products = pd.DataFrame(
        {
            "product_id": p["product_id"],
            "category_pt": p["product_category_name"],
            # The source has a long-standing typo ("lenght"); we normalise it here.
            "name_len": _num(p["product_name_lenght"], "product_name_lenght"),
            "desc_len": _num(p["product_description_lenght"], "product_description_lenght"),
            "photos_qty": _num(p["product_photos_qty"], "product_photos_qty"),
            "weight_g": _num(p["product_weight_g"], "product_weight_g"),
            "length_cm": _num(p["product_length_cm"], "product_length_cm"),
            "height_cm": _num(p["product_height_cm"], "product_height_cm"),
            "width_cm": _num(p["product_width_cm"], "product_width_cm"),
        }
    )

    o = raw["orders"]
    orders = pd.DataFrame(
        {
            "order_id": o["order_id"],
            "customer_id": o["customer_id"],
            "status": o["order_status"],
            "purchase_ts": _ts(o["order_purchase_timestamp"], "order_purchase_timestamp"),
            "approved_ts": _ts(o["order_approved_at"], "order_approved_at"),
            "carrier_ts": _ts(o["order_delivered_carrier_date"], "order_delivered_carrier_date"),
            "delivered_ts": _ts(o["order_delivered_customer_date"], "order_delivered_customer_date"),
            "estimated_ts": _ts(o["order_estimated_delivery_date"], "order_estimated_delivery_date"),
        }
    )

    i = raw["order_items"]
    items = pd.DataFrame(
        {
            "order_id": i["order_id"],
            "item_no": _num(i["order_item_id"], "order_item_id").astype("int64"),
            "product_id": i["product_id"],
            "seller_id": i["seller_id"],
            "shipping_limit_ts": _ts(i["shipping_limit_date"], "shipping_limit_date"),
            "price": _num(i["price"], "price"),
            "freight": _num(i["freight_value"], "freight_value"),
        }
    )

    pay = raw["order_payments"]
    payments = pd.DataFrame(
        {
            "order_id": pay["order_id"],
            "sequential": _num(pay["payment_sequential"], "payment_sequential").astype("int64"),
            "type": pay["payment_type"],
            "installments": _num(pay["payment_installments"], "payment_installments").astype("int64"),
            "value": _num(pay["payment_value"], "payment_value"),
        }
    )

    r = raw["order_reviews"]
    reviews = pd.DataFrame(
        {
            "review_id": r["review_id"],
            "order_id": r["order_id"],
            "score": _num(r["review_score"], "review_score").astype("int64"),
            "comment_title": r["review_comment_title"],
            "comment_message": r["review_comment_message"],
            "created_ts": _ts(r["review_creation_date"], "review_creation_date"),
            "answered_ts": _ts(r["review_answer_timestamp"], "review_answer_timestamp"),
        }
    )

    return {
        "customers": customers,
        "sellers": sellers,
        "category_translation": translation,
        "products": products,
        "orders": orders,
        "order_items": items,
        "order_payments": payments,
        "order_reviews": reviews,
    }


def _structural_checks(frames: dict[str, pd.DataFrame], strict: bool) -> list[str]:
    """Violations that make the data unusable. Returned as messages; raised by the caller."""
    problems: list[str] = []
    if strict:
        for table, expected in EXPECTED_ROWS.items():
            got = len(frames[table])
            if got != expected:
                problems.append(f"{table}: {got:,} rows, expected {expected:,}")
    for table, keys in {
        "customers": ["customer_id"],
        "sellers": ["seller_id"],
        "products": ["product_id"],
        "orders": ["order_id"],
        "order_items": ["order_id", "item_no"],
        "order_payments": ["order_id", "sequential"],
    }.items():
        dupes = int(frames[table].duplicated(subset=keys).sum())
        if dupes:
            problems.append(f"{table}: {dupes} duplicate primary keys {keys}")
    if not frames["order_reviews"]["score"].between(1, 5).all():
        problems.append("order_reviews: score outside 1-5")
    for table, col in [("order_items", "price"), ("order_items", "freight"), ("order_payments", "value")]:
        if (frames[table][col] < 0).any():
            problems.append(f"{table}.{col}: negative values")
    return problems


def quality_report(frames: dict[str, pd.DataFrame]) -> dict[str, object]:
    """Counts of known data-quality quirks. These are reported, not fixed or rejected."""
    o, items, pay, rev = frames["orders"], frames["order_items"], frames["order_payments"], frames["order_reviews"]
    prod, trans = frames["products"], frames["category_translation"]

    delivered = o["delivered_ts"].notna()
    status_delivered = o["status"] == "delivered"
    purchase, delivered_ts = o["purchase_ts"], o["delivered_ts"]

    def orphans(child: pd.Series, parent: pd.Series) -> int:
        return int((~child.dropna().isin(parent)).sum())

    reviews_per_order = rev.groupby("order_id").size()
    return {
        "row_counts": {t: len(df) for t, df in frames.items()},
        "orders_by_status": o["status"].value_counts().to_dict(),
        "referential_integrity": {
            "orders_without_customer": orphans(o["customer_id"], frames["customers"]["customer_id"]),
            "items_without_order": orphans(items["order_id"], o["order_id"]),
            "items_without_product": orphans(items["product_id"], prod["product_id"]),
            "items_without_seller": orphans(items["seller_id"], frames["sellers"]["seller_id"]),
            "payments_without_order": orphans(pay["order_id"], o["order_id"]),
            "reviews_without_order": orphans(rev["order_id"], o["order_id"]),
        },
        "timestamp_anomalies": {
            "delivered_status_but_no_delivery_date": int((status_delivered & ~delivered).sum()),
            "delivery_date_but_not_delivered_status": int((~status_delivered & delivered).sum()),
            "delivered_before_purchase": int((delivered_ts < purchase).sum()),
            "approved_before_purchase": int((o["approved_ts"] < purchase).sum()),
            "carrier_pickup_before_purchase": int((o["carrier_ts"] < purchase).sum()),
        },
        "coverage_gaps": {
            "orders_without_items": int((~o["order_id"].isin(items["order_id"])).sum()),
            "orders_without_payment": int((~o["order_id"].isin(pay["order_id"])).sum()),
            "orders_without_review": int((~o["order_id"].isin(rev["order_id"])).sum()),
            "orders_with_multiple_reviews": int((reviews_per_order > 1).sum()),
            "review_ids_used_by_multiple_orders": int((rev.groupby("review_id")["order_id"].nunique() > 1).sum()),
            "products_without_category": int(prod["category_pt"].isna().sum()),
            "product_categories_without_translation": int(
                (~prod["category_pt"].dropna().drop_duplicates().isin(trans["category_pt"])).sum()
            ),
        },
    }


def build_database(raw_dir: str | Path, db_path: str | Path, *, strict: bool = True) -> dict[str, object]:
    """Builds the SQLite database from raw CSVs and returns the data-quality report.

    strict=True additionally requires the official Kaggle row counts (use False for test fixtures).
    """
    raw_dir, db_path = Path(raw_dir), Path(db_path)
    frames = load_frames(raw_dir)
    problems = _structural_checks(frames, strict)
    if problems:
        raise DataValidationError("Raw data failed validation:\n  - " + "\n  - ".join(problems))

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript((SQL_DIR / "00_schema.sql").read_text())
        for table in LOAD_ORDER:  # parents before children so foreign keys are satisfiable
            frames[table].to_sql(table, conn, if_exists="append", index=False, chunksize=20_000)
        conn.executescript((SQL_DIR / "01_order_facts.sql").read_text())
        conn.commit()
    finally:
        conn.close()
    return quality_report(frames)


def write_quality_report(report: dict[str, object], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(report, indent=2) + "\n")
