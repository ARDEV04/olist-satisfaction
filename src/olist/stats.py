"""Statistical analysis on top of the SQL layer.

Every function returns plain dicts of floats so results serialise straight to JSON.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

LOW_REVIEW_MAX = 2  # a review of 1 or 2 stars counts as "unhappy"


def compare_scores(df: pd.DataFrame, n_boot: int = 5_000, seed: int = 42) -> dict[str, float]:
    """Compares review scores of late vs on-time orders.

    * Mann-Whitney U, because review scores are ordinal and heavily skewed.
    * Rank-biserial correlation and the common-language effect size (probability that a random
      on-time order scores higher than a random late one): with ~96k orders any difference is
      "significant", so the magnitude is what matters.
    * A bootstrap CI for the difference in means. Scores are integers 1-5, so resampling a
      group is exactly a multinomial draw over the five score counts (fast and exact).
    """
    late = df.loc[df["is_late"] == 1, "review_score"].to_numpy()
    ontime = df.loc[df["is_late"] == 0, "review_score"].to_numpy()

    u, p = stats.mannwhitneyu(ontime, late, alternative="two-sided", method="asymptotic")
    n1, n2 = len(ontime), len(late)

    rng = np.random.default_rng(seed)
    values = np.arange(1, 6)

    def boot_means(sample: np.ndarray) -> np.ndarray:
        counts = np.bincount(sample, minlength=6)[1:]
        draws = rng.multinomial(len(sample), counts / counts.sum(), size=n_boot)
        return draws @ values / len(sample)

    diffs = boot_means(ontime) - boot_means(late)
    return {
        "n_on_time": float(n1),
        "n_late": float(n2),
        "mean_score_on_time": float(ontime.mean()),
        "mean_score_late": float(late.mean()),
        "mean_difference": float(ontime.mean() - late.mean()),
        "mean_difference_ci95_low": float(np.percentile(diffs, 2.5)),
        "mean_difference_ci95_high": float(np.percentile(diffs, 97.5)),
        "low_review_rate_on_time": float((ontime <= LOW_REVIEW_MAX).mean()),
        "low_review_rate_late": float((late <= LOW_REVIEW_MAX).mean()),
        "mann_whitney_u": float(u),
        "p_value": float(p),
        "rank_biserial": float(2 * u / (n1 * n2) - 1),
        "prob_on_time_scores_higher": float(u / (n1 * n2)),
    }


def late_share_of_unhappy(df: pd.DataFrame) -> dict[str, float]:
    """How much of the unhappiness is explained by lateness alone?"""
    low = df["review_score"] <= LOW_REVIEW_MAX
    late = df["is_late"] == 1
    return {
        "late_share_of_orders": float(late.mean()),
        "late_share_of_low_reviews": float((late & low).sum() / low.sum()),
        "low_review_rate_overall": float(low.mean()),
    }


def _bucket(delay_days: pd.Series) -> pd.Categorical:
    bins = [-np.inf, 0, 3, 7, np.inf]
    labels = ["on_time_or_early", "late_0_3d", "late_3_7d", "late_7d_plus"]
    return pd.cut(delay_days, bins=bins, labels=labels, right=True)


def low_review_model(df: pd.DataFrame) -> dict[str, object]:
    """Logistic regression for P(1-2 star review), controlling for the things that also
    differ between late and on-time orders (price, freight, basket size, sellers, region).

    Two specifications:
      * binary : is_late
      * dose   : delay buckets vs on-time (shows the effect is a threshold, not a slope)
    Odds ratios are reported with 95% confidence intervals.
    """
    d = df.dropna(subset=["items_value", "freight_share", "max_installments", "n_items", "n_sellers"]).copy()
    d["low_review"] = (d["review_score"] <= LOW_REVIEW_MAX).astype(int)
    d["log_price"] = np.log1p(d["items_value"])
    d["multi_seller"] = (d["n_sellers"] > 1).astype(int)
    d["installments"] = d["max_installments"].clip(upper=12)
    d["delay_bucket"] = _bucket(d["delay_days"])

    controls = "log_price + freight_share + n_items + multi_seller + installments + C(customer_state)"
    binary = smf.logit(f"low_review ~ is_late + {controls}", data=d).fit(disp=0, maxiter=200)
    dose = smf.logit(f"low_review ~ C(delay_bucket, Treatment('on_time_or_early')) + {controls}", data=d).fit(
        disp=0, maxiter=200
    )

    def odds(model: object, term: str) -> dict[str, float]:
        coef = model.params[term]  # type: ignore[attr-defined]
        lo, hi = model.conf_int().loc[term]  # type: ignore[attr-defined]
        return {
            "odds_ratio": float(np.exp(coef)),
            "ci95_low": float(np.exp(lo)),
            "ci95_high": float(np.exp(hi)),
            "p_value": float(model.pvalues[term]),  # type: ignore[attr-defined]
        }

    dose_terms = {t.split("[T.")[1].rstrip("]"): t for t in dose.params.index if t.startswith("C(delay_bucket")}
    return {
        "n": int(len(d)),
        "late_binary": odds(binary, "is_late"),
        "late_binary_pseudo_r2": float(binary.prsquared),
        "dose_response": {bucket: odds(dose, term) for bucket, term in dose_terms.items()},
        "controls": [
            "log item value",
            "freight share",
            "items in basket",
            "multiple sellers",
            "instalments",
            "customer state",
        ],
    }


def seller_concentration(scorecard: pd.DataFrame, top_share: float = 0.10) -> dict[str, float]:
    """Is lateness spread evenly, or concentrated in a few sellers?

    Among sellers with enough volume to be meaningful (eligible), compare the worst decile by
    late RATE with everyone else, and measure how much of all lateness the top decile by late
    COUNT accounts for.
    """
    s = scorecard[scorecard["eligible"] == 1].copy()
    n_top = max(1, int(round(len(s) * top_share)))

    worst = s.sort_values(["late_rate", "orders"], ascending=[False, False]).head(n_top)
    rest = s.drop(worst.index)
    by_count = s.sort_values("late_orders", ascending=False).head(n_top)

    return {
        "eligible_sellers": float(len(s)),
        "decile_size": float(n_top),
        "worst_decile_late_rate_min": float(worst["late_rate"].min()),
        "worst_decile_share_of_orders": float(worst["orders"].sum() / s["orders"].sum()),
        "worst_decile_share_of_late_orders": float(worst["late_orders"].sum() / s["late_orders"].sum()),
        "worst_decile_late_rate": float(worst["late_orders"].sum() / worst["orders"].sum()),
        "worst_decile_avg_score": float((worst["avg_score"] * worst["orders"]).sum() / worst["orders"].sum()),
        "other_sellers_late_rate": float(rest["late_orders"].sum() / rest["orders"].sum()),
        "other_sellers_avg_score": float((rest["avg_score"] * rest["orders"]).sum() / rest["orders"].sum()),
        "top_decile_by_late_count_share_of_late_orders": float(by_count["late_orders"].sum() / s["late_orders"].sum()),
        "median_seller_late_rate": float(s["late_rate"].median()),
    }


def counterfactual_uplift(df: pd.DataFrame, scorecard: pd.DataFrame, top_share: float = 0.10) -> dict[str, float | str]:
    """ESTIMATE of the upside if the worst-decile sellers delivered at the median seller's late rate.

    Assumes the late-vs-on-time satisfaction gap is causal and identical for those sellers'
    orders. It is an upper-bound style estimate, not a forecast: some lateness is the carrier's
    or the region's fault, not the seller's.
    """
    s = scorecard[scorecard["eligible"] == 1]
    n_top = max(1, int(round(len(s) * top_share)))
    worst = s.sort_values(["late_rate", "orders"], ascending=[False, False]).head(n_top)
    median_rate = float(s["late_rate"].median())

    avoidable_late = float(((worst["late_rate"] - median_rate).clip(lower=0) * worst["orders"]).sum())

    late = df[df["is_late"] == 1]["review_score"]
    ontime = df[df["is_late"] == 0]["review_score"]
    n = len(df)
    score_gap = float(ontime.mean() - late.mean())
    low_gap = float((late <= LOW_REVIEW_MAX).mean() - (ontime <= LOW_REVIEW_MAX).mean())

    return {
        "assumption": "late-vs-on-time satisfaction gap is causal and applies equally to these sellers' orders",
        "worst_decile_sellers": float(n_top),
        "target_late_rate_median_seller": median_rate,
        "avoidable_late_orders": avoidable_late,
        "avoidable_late_orders_share_of_all_late": avoidable_late / float((df["is_late"] == 1).sum()),
        "platform_late_rate_before": float(df["is_late"].mean()),
        "platform_late_rate_after": float((df["is_late"].sum() - avoidable_late) / n),
        "platform_avg_score_uplift_up_to": avoidable_late * score_gap / n,
        "unhappy_reviews_avoided_up_to": avoidable_late * low_gap,
        "platform_low_review_rate_before": float((df["review_score"] <= LOW_REVIEW_MAX).mean()),
    }


def state_summary(df: pd.DataFrame, min_orders: int = 300) -> pd.DataFrame:
    """Late rate, delivery time and satisfaction by customer state."""
    g = df.groupby("customer_state").agg(
        orders=("order_id", "size"),
        late_rate=("is_late", "mean"),
        avg_delivery_days=("delivery_days", "mean"),
        avg_score=("review_score", "mean"),
    )
    return g[g["orders"] >= min_orders].sort_values("late_rate", ascending=False).round(4).reset_index()


def promise_padding(df: pd.DataFrame) -> dict[str, float]:
    """How conservative are the delivery promises? (negative delay = arrived early)"""
    d = df["delay_days"]
    return {
        "share_delivered_before_promise": float((d <= 0).mean()),
        "median_days_early": float(-d.median()),
        "share_delivered_10_plus_days_early": float((d <= -10).mean()),
        "median_actual_delivery_days": float(df["delivery_days"].median()),
    }


def retention_summary(cohorts: pd.DataFrame, rfm: pd.DataFrame) -> dict[str, float]:
    """Repeat purchase is the structural weakness of the marketplace."""
    later = cohorts[cohorts["months_since"] >= 1]
    repeat = rfm.loc[rfm["segment"] == "Repeat buyers", "customers"].sum()
    return {
        "repeat_customer_rate": float(repeat / rfm["customers"].sum()),
        "avg_month1_retention": float(cohorts.loc[cohorts["months_since"] == 1, "retention"].mean()),
        "avg_retention_months_1_to_12": float(later[later["months_since"] <= 12]["retention"].mean()),
    }


def peak_lateness(df: pd.DataFrame, threshold: float = 0.12, min_orders: int = 500) -> dict[str, object]:
    """Months where the late rate reaches `threshold`: how much of the lateness do they hold?"""
    m = df.groupby("purchase_month").agg(orders=("order_id", "size"), late=("is_late", "sum"))
    m = m[m["orders"] >= min_orders]
    m["late_rate"] = m["late"] / m["orders"]
    peaks = m[m["late_rate"] >= threshold]
    rest = m.drop(peaks.index)
    return {
        "threshold": threshold,
        "peak_months": [str(x) for x in peaks.index],
        "peak_late_rates": {str(i): round(float(r), 4) for i, r in peaks["late_rate"].items()},
        "peak_months_share_of_orders": float(peaks["orders"].sum() / len(df)),
        "peak_months_share_of_late_orders": float(peaks["late"].sum() / df["is_late"].sum()),
        "other_months_median_late_rate": float(rest["late_rate"].median()),
    }


def promise_recalibration(df: pd.DataFrame, min_orders: int = 300) -> dict[str, object]:
    """ESTIMATE: what if promised delivery dates were padded in the regions that run late?

    For every state with a late rate above the platform average, find the extra buffer (days)
    that would bring it down to the platform rate, and count the late orders that would then
    have arrived within the new promise.

    Assumptions (stated, not hidden): customers judge delivery against the promised date, and
    a longer promise does not reduce conversion. The second one is untested here, so treat the
    result as an upper bound that needs an A/B test before anyone ships it.
    """
    platform = float(df["is_late"].mean())
    rows = []
    for state, g in df.groupby("customer_state"):
        if len(g) < min_orders or g["is_late"].mean() <= platform:
            continue
        buffer_days = max(0.0, float(g["delay_days"].quantile(1 - platform)))
        avoided = int(((g["delay_days"] > 0) & (g["delay_days"] <= buffer_days)).sum())
        rows.append(
            {
                "state": state,
                "orders": len(g),
                "late_rate": float(g["is_late"].mean()),
                "buffer_days": buffer_days,
                "late_orders_avoided": avoided,
            }
        )
    table = pd.DataFrame(rows).sort_values("late_orders_avoided", ascending=False)

    late = df.loc[df["is_late"] == 1, "review_score"]
    ontime = df.loc[df["is_late"] == 0, "review_score"]
    avoided_total = float(table["late_orders_avoided"].sum())
    return {
        "assumption": "customers judge delivery against the promised date; a longer promise does not reduce conversion (untested)",
        "target_late_rate": platform,
        "states_affected": int(len(table)),
        "weighted_avg_buffer_days": float((table["buffer_days"] * table["orders"]).sum() / table["orders"].sum()),
        "late_orders_avoided": avoided_total,
        "share_of_all_late_orders": avoided_total / float(df["is_late"].sum()),
        "platform_avg_score_uplift_up_to": avoided_total * float(ontime.mean() - late.mean()) / len(df),
        "unhappy_reviews_avoided_up_to": avoided_total
        * float((late <= LOW_REVIEW_MAX).mean() - (ontime <= LOW_REVIEW_MAX).mean()),
        "by_state": [
            {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in table.to_dict("records")
        ],
    }


def reactivation_scenario(rfm: pd.DataFrame, rate: float = 0.01) -> dict[str, float | str]:
    """Simple arithmetic scenario (not a forecast): win back `rate` of lapsed high-value customers."""
    seg = rfm.set_index("segment").loc["Lapsed high-value"]
    total = float(rfm["revenue"].sum())
    added = float(seg["customers"] * rate * seg["avg_spend"])
    return {
        "scenario": f"{rate:.0%} of lapsed high-value customers place one more order at their average spend",
        "lapsed_high_value_customers": float(seg["customers"]),
        "avg_spend": float(seg["avg_spend"]),
        "added_revenue": added,
        "added_revenue_share_of_total": added / total,
    }
