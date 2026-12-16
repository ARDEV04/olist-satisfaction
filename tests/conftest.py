"""A small synthetic dataset with the same shape as the Olist CSVs and a known answer."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from olist.db import RAW_FILES, build_database

N_ORDERS = 600
STATES = ["SP", "RJ", "BA"]


def _fmt(ts: datetime | None) -> str:
    return "" if ts is None else ts.strftime("%Y-%m-%d %H:%M:%S")


def write_raw(raw: Path, seed: int = 7) -> dict[str, pd.DataFrame]:
    """Writes synthetic CSVs. Late orders get low scores by construction (about 1.5 vs 4.5)."""
    rng = np.random.default_rng(seed)
    raw.mkdir(parents=True, exist_ok=True)
    base = datetime(2017, 1, 1, 12, 0, 0)

    sellers = pd.DataFrame(
        {
            "seller_id": [f"s{i}" for i in range(6)],
            "seller_zip_code_prefix": ["01001"] * 6,
            "seller_city": ["sao paulo"] * 6,
            "seller_state": ["SP"] * 3 + ["RJ"] * 3,
        }
    )
    products = pd.DataFrame(
        {
            "product_id": [f"p{i}" for i in range(5)],
            "product_category_name": ["beleza", "esporte", "beleza", "esporte", None],
            "product_name_lenght": [40] * 5,
            "product_description_lenght": [300] * 5,
            "product_photos_qty": [1] * 5,
            "product_weight_g": [500] * 5,
            "product_length_cm": [20] * 5,
            "product_height_cm": [10] * 5,
            "product_width_cm": [15] * 5,
        }
    )
    translation = pd.DataFrame(
        {"product_category_name": ["beleza", "esporte"], "product_category_name_english": ["beauty", "sports"]}
    )

    customers, orders, items, payments, reviews = [], [], [], [], []
    for i in range(N_ORDERS):
        cid, uid = f"c{i}", f"u{i % 450}"  # some customers order more than once
        state = STATES[i % 3]
        purchase = base + timedelta(days=int(i % 300), hours=int(i % 7))
        estimated = purchase + timedelta(days=15)
        late = i % 5 == 0
        delivered = (
            estimated + timedelta(days=int(rng.integers(2, 10)))
            if late
            else estimated - timedelta(days=int(rng.integers(1, 8)))
        )
        status = "delivered"
        if i % 50 == 1:  # never delivered
            status, delivered = "canceled", None
        customers.append(
            {
                "customer_id": cid,
                "customer_unique_id": uid,
                "customer_zip_code_prefix": "01001",
                "customer_city": "x",
                "customer_state": state,
            }
        )
        orders.append(
            {
                "order_id": f"o{i}",
                "customer_id": cid,
                "order_status": status,
                "order_purchase_timestamp": _fmt(purchase),
                "order_approved_at": _fmt(purchase + timedelta(hours=1)),
                "order_delivered_carrier_date": _fmt(purchase + timedelta(days=2)),
                "order_delivered_customer_date": _fmt(delivered),
                "order_estimated_delivery_date": _fmt(estimated),
            }
        )
        n_items = 1 + (i % 3 == 0)
        for k in range(n_items):
            items.append(
                {
                    "order_id": f"o{i}",
                    "order_item_id": k + 1,
                    "product_id": f"p{(i + k) % 5}",
                    "seller_id": f"s{(i + k) % 6}",
                    "shipping_limit_date": _fmt(purchase + timedelta(days=3)),
                    "price": 100.0 - 40 * k,  # item 1 is always the most expensive
                    "freight_value": 10.0,
                }
            )
        payments.append(
            {
                "order_id": f"o{i}",
                "payment_sequential": 1,
                "payment_type": "credit_card",
                "payment_installments": 1 + i % 4,
                "payment_value": 110.0,
            }
        )
        if i % 40 != 2:  # a few orders have no review
            score = int(np.clip(round(rng.normal(1.5 if late else 4.5, 0.6)), 1, 5))
            reviews.append(
                {
                    "review_id": f"r{i}",
                    "order_id": f"o{i}",
                    "review_score": score,
                    "review_comment_title": "",
                    "review_comment_message": "",
                    "review_creation_date": _fmt(purchase + timedelta(days=20)),
                    "review_answer_timestamp": _fmt(purchase + timedelta(days=21)),
                }
            )
    # order o4 gets a second, later review: the later one must win
    reviews.append(
        {
            "review_id": "r4b",
            "order_id": "o4",
            "review_score": 1,
            "review_comment_title": "",
            "review_comment_message": "",
            "review_creation_date": _fmt(base + timedelta(days=60)),
            "review_answer_timestamp": _fmt(base + timedelta(days=61)),
        }
    )

    frames = {
        "customers": pd.DataFrame(customers),
        "sellers": sellers,
        "products": products,
        "category_translation": translation,
        "orders": pd.DataFrame(orders),
        "order_items": pd.DataFrame(items),
        "order_payments": pd.DataFrame(payments),
        "order_reviews": pd.DataFrame(reviews),
    }
    for table, df in frames.items():
        df.to_csv(raw / RAW_FILES[table], index=False)
    return frames


@pytest.fixture(scope="session")
def raw_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("raw")
    write_raw(path)
    return path


@pytest.fixture(scope="session")
def db_path(raw_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("db") / "test.db"
    build_database(raw_dir, path, strict=False)
    return path


@pytest.fixture()
def conn(db_path: Path):
    c = sqlite3.connect(db_path)
    yield c
    c.close()
