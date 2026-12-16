import pandas as pd

from olist.queries import analysis_frame


def facts(conn) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM order_facts", conn).set_index("order_id")


def test_latest_review_wins(conn):
    assert facts(conn).loc["o4", "review_score"] == 1  # the second, later review


def test_primary_item_is_most_expensive(conn):
    f = facts(conn)
    assert f.loc["o0", "n_items"] == 2
    assert f.loc["o0", "items_value"] == 160.0  # 100 + 60


def test_delay_sign_matches_lateness(conn):
    f = facts(conn).dropna(subset=["delay_days"])
    assert ((f["delay_days"] > 0) == (f["is_late"] == 1)).all()


def test_undelivered_orders_are_not_analysable(conn):
    f = facts(conn)
    assert f.loc["o1", "analyzable"] == 0
    assert pd.isna(f.loc["o1", "is_late"])


def test_unreviewed_orders_are_not_analysable(conn):
    assert facts(conn).loc["o2", "analyzable"] == 0


def test_analysis_frame_is_complete(conn):
    df = analysis_frame(conn)
    assert len(df) > 0
    assert df[["review_score", "delay_days", "is_late"]].notna().all().all()
    assert df["review_score"].between(1, 5).all()


def test_synthetic_late_orders_score_lower(conn):
    df = analysis_frame(conn)
    assert df[df.is_late == 1].review_score.mean() < df[df.is_late == 0].review_score.mean() - 2
