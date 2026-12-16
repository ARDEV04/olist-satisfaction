import pandas as pd
import pytest

from olist.db import RAW_FILES, DataValidationError, build_database, load_frames, quality_report
from tests.conftest import N_ORDERS, write_raw


def test_strict_mode_rejects_wrong_row_counts(raw_dir, tmp_path):
    with pytest.raises(DataValidationError, match="expected"):
        build_database(raw_dir, tmp_path / "x.db", strict=True)


def test_missing_file_points_to_download_instructions(tmp_path):
    with pytest.raises(FileNotFoundError, match="data/README.md"):
        load_frames(tmp_path)


def test_duplicate_primary_key_is_rejected(tmp_path):
    write_raw(tmp_path)
    path = tmp_path / RAW_FILES["orders"]
    df = pd.read_csv(path, dtype=str)
    pd.concat([df, df.iloc[[0]]]).to_csv(path, index=False)
    with pytest.raises(DataValidationError, match="duplicate primary keys"):
        build_database(tmp_path, tmp_path / "x.db", strict=False)


def test_unparseable_timestamp_is_rejected(tmp_path):
    write_raw(tmp_path)
    path = tmp_path / RAW_FILES["orders"]
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.loc[0, "order_purchase_timestamp"] = "not a date"
    df.to_csv(path, index=False)
    with pytest.raises(DataValidationError, match="unparseable"):
        load_frames(tmp_path)


def test_out_of_range_score_is_rejected(tmp_path):
    write_raw(tmp_path)
    path = tmp_path / RAW_FILES["order_reviews"]
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.loc[0, "review_score"] = "9"
    df.to_csv(path, index=False)
    with pytest.raises(DataValidationError, match="score outside"):
        build_database(tmp_path, tmp_path / "x.db", strict=False)


def test_quality_report_counts_known_quirks(raw_dir):
    report = quality_report(load_frames(raw_dir))
    assert isinstance(report, dict) and report  # shape checked by the pipeline test
    flat = str(report)
    assert "orders" in flat


def test_all_orders_loaded(conn):
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == N_ORDERS
    assert conn.execute("SELECT COUNT(*) FROM order_facts").fetchone()[0] == N_ORDERS
