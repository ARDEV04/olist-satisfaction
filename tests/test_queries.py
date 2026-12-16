import pytest

from olist.queries import QUERIES, run_query


@pytest.mark.parametrize("name", list(QUERIES))
def test_every_query_runs(conn, name):
    df = run_query(
        conn,
        name,
        **({"min_orders": 1} if "min_orders" in QUERIES[name][1] else {}),
        **({"min_cohort_size": 1} if "min_cohort_size" in QUERIES[name][1] else {}),
    )
    assert list(df.columns)


def test_delay_buckets_cover_all_analysable_orders(conn):
    df = run_query(conn, "delay_vs_satisfaction")
    total = conn.execute("SELECT COUNT(*) FROM order_facts WHERE analyzable = 1").fetchone()[0]
    assert df["orders"].sum() == total
    assert df["share_of_orders"].sum() == pytest.approx(1.0, abs=1e-3)  # shares are rounded


def test_seller_scorecard_respects_minimum(conn):
    df = run_query(conn, "seller_scorecard", min_orders=50)
    assert (df["orders"] >= 50).all()


def test_rfm_shares_sum_to_one(conn):
    df = run_query(conn, "rfm_segments")
    assert df["share_of_customers"].sum() == pytest.approx(1.0, abs=1e-6)
    assert df["share_of_revenue"].sum() == pytest.approx(1.0, abs=1e-6)
