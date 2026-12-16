import pytest

from olist import stats
from olist.queries import analysis_frame, run_query


@pytest.fixture()
def df(conn):
    return analysis_frame(conn)


def test_compare_scores_direction_and_ci(df):
    r = stats.compare_scores(df, n_boot=300)
    assert r["mean_score_on_time"] > r["mean_score_late"]
    assert r["mean_difference_ci95_low"] <= r["mean_difference"] <= r["mean_difference_ci95_high"]
    assert 0.5 < r["prob_on_time_scores_higher"] <= 1.0


def test_bootstrap_is_deterministic(df):
    assert stats.compare_scores(df, n_boot=200, seed=1) == stats.compare_scores(df, n_boot=200, seed=1)


def test_late_share_of_unhappy(df):
    r = stats.late_share_of_unhappy(df)
    assert r["late_share_of_orders"] == pytest.approx(df.is_late.mean())
    assert r["late_share_of_low_reviews"] > r["late_share_of_orders"]


def test_state_summary_applies_threshold(df):
    out = stats.state_summary(df, min_orders=1)
    assert set(out["customer_state"]) <= {"SP", "RJ", "BA"}
    assert len(stats.state_summary(df, min_orders=10**6)) == 0


def test_promise_padding_is_a_share(df):
    r = stats.promise_padding(df)
    assert all(0 <= v <= 1 for k, v in r.items() if "share" in k or "rate" in k)


def test_seller_concentration_shares_bounded(conn):
    sc = run_query(conn, "seller_scorecard", min_orders=1)
    r = stats.seller_concentration(sc)
    assert 0 <= r["worst_decile_share_of_orders"] <= 1
    assert 0 <= r["worst_decile_share_of_late_orders"] <= 1


def test_reactivation_scenario_scales_with_rate(conn):
    rfm = run_query(conn, "rfm_segments")
    a = stats.reactivation_scenario(rfm, rate=0.01)["added_revenue"]
    b = stats.reactivation_scenario(rfm, rate=0.02)["added_revenue"]
    assert b == pytest.approx(2 * a)
