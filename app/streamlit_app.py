"""Interactive dashboard over the pre-computed analysis snapshot.

    streamlit run app/streamlit_app.py

It reads the small CSV/JSON files in reports/ (produced by `python -m olist.pipeline analyze`),
so it runs anywhere without the raw dataset. Set OLIST_REPORTS_DIR to point at another folder.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

REPORTS = Path(os.environ.get("OLIST_REPORTS_DIR", Path(__file__).resolve().parents[1] / "reports"))
RED, BLUE, GREY = "#dc2626", "#2563eb", "#6b7280"

st.set_page_config(page_title="Olist: delivery and satisfaction", page_icon=":package:", layout="wide")


@st.cache_data
def load_csv(name: str, mtime: float) -> pd.DataFrame:  # mtime is part of the cache key
    return pd.read_csv(REPORTS / "snapshot" / f"{name}.csv")


@st.cache_data
def load_results(mtime: float) -> dict:
    return json.loads((REPORTS / "results.json").read_text())


def csv(name: str) -> pd.DataFrame:
    return load_csv(name, (REPORTS / "snapshot" / f"{name}.csv").stat().st_mtime)


def results() -> dict:
    return load_results((REPORTS / "results.json").stat().st_mtime)


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


if not (REPORTS / "results.json").exists():
    st.error(f"No analysis found in {REPORTS}. Run `python -m olist.pipeline all` first.")
    st.stop()

res = results()
kpi = csv("kpis").iloc[0]

st.title("Why do Olist customers leave bad reviews?")
st.caption(
    f"{int(kpi.orders):,} orders, {res['dataset']['first_month']} to {res['dataset']['last_month']}. "
    f"{int(kpi.analyzable_orders):,} delivered orders with a review are analysed."
)

tab_overview, tab_delay, tab_where, tab_sellers, tab_customers = st.tabs(
    ["Overview", "Delivery vs satisfaction", "Where it happens", "Sellers", "Customers"]
)

# ---------------------------------------------------------------------------------------- overview
with tab_overview:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Late deliveries", pct(kpi.late_rate))
    c2.metric("Average review score", f"{kpi.avg_review_score:.2f} / 5")
    c3.metric("1-2 star reviews that are late orders", pct(kpi.late_share_of_low_reviews, 0))
    c4.metric("Customers who buy again", pct(kpi.repeat_customer_rate))

    lv = res["late_vs_on_time"]
    st.markdown(
        f"**Late orders score {lv['mean_score_late']:.2f} on average, on-time orders {lv['mean_score_on_time']:.2f}.** "
        f"{pct(lv['low_review_rate_late'], 0)} of late orders get a 1-2 star review versus "
        f"{pct(lv['low_review_rate_on_time'], 0)} of on-time orders. Lateness is only "
        f"{pct(res['headline']['late_share_of_orders'], 0)} of orders but "
        f"{pct(res['headline']['late_share_of_low_reviews'], 0)} of the unhappy reviews, so fixing delivery "
        "helps a lot but cannot fix everything."
    )

    monthly = csv("monthly_trend")
    base = alt.Chart(monthly).encode(x=alt.X("purchase_month:O", title="Purchase month", axis=alt.Axis(labelAngle=-45)))
    late = base.mark_line(point=True, color=RED).encode(
        y=alt.Y("late_rate:Q", title="Late deliveries", axis=alt.Axis(format="%", titleColor=RED))
    )
    score = base.mark_line(point=True, color=BLUE).encode(
        y=alt.Y(
            "avg_score:Q",
            title="Average review score",
            scale=alt.Scale(domain=[3.5, 4.5]),
            axis=alt.Axis(titleColor=BLUE),
        )
    )
    st.altair_chart(alt.layer(late, score).resolve_scale(y="independent").properties(height=320), width="stretch")
    peaks = res["peak_lateness"]
    st.caption(
        f"Months with 12%+ late deliveries ({', '.join(peaks['peak_months'])}) hold "
        f"{pct(peaks['peak_months_share_of_orders'], 0)} of orders but {pct(peaks['peak_months_share_of_late_orders'], 0)} "
        "of all late orders."
    )

# ----------------------------------------------------------------------------------- delivery vs score
with tab_delay:
    delay = csv("delay_vs_satisfaction").copy()
    delay["bucket"] = (
        delay["delay_bucket"].str.split(". ", n=1).str[1].str.replace(" (up to 3 days early)", "", regex=False)
    )
    order = list(delay["bucket"])
    bars = (
        alt.Chart(delay)
        .mark_bar()
        .encode(
            x=alt.X("bucket:N", sort=order, title=None, axis=alt.Axis(labelAngle=-30)),
            y=alt.Y("avg_score:Q", title="Average review score", scale=alt.Scale(domain=[0, 5])),
            color=alt.condition(alt.datum.avg_score < 3, alt.value(RED), alt.value(BLUE)),
            tooltip=["bucket", "orders", "avg_score", alt.Tooltip("low_review_rate:Q", format=".1%")],
        )
        .properties(height=320)
    )
    st.altair_chart(bars, width="stretch")
    st.caption("Buckets compare the actual delivery date with the date promised at purchase.")
    model = res["logistic_model"]
    dose = model["dose_response"]
    st.markdown(
        f"**After controlling for price, freight share, basket size, number of sellers, instalments and state**, "
        f"a late order has **{model['late_binary']['odds_ratio']:.1f}x** the odds of a 1-2 star review "
        f"(95% CI {model['late_binary']['ci95_low']:.1f} to {model['late_binary']['ci95_high']:.1f}). "
        f"The effect is a threshold, not a slope: {dose['late_0_3d']['odds_ratio']:.1f}x when 0-3 days late, "
        f"{dose['late_3_7d']['odds_ratio']:.0f}x at 3-7 days and {dose['late_7d_plus']['odds_ratio']:.0f}x beyond 7 days."
    )
    st.dataframe(
        delay[["bucket", "orders", "avg_score", "low_review_rate", "five_star_rate", "share_of_orders"]],
        hide_index=True,
        column_config={
            "low_review_rate": st.column_config.NumberColumn("1-2 star rate", format="percent"),
            "five_star_rate": st.column_config.NumberColumn("5 star rate", format="percent"),
            "share_of_orders": st.column_config.NumberColumn("share of orders", format="percent"),
        },
    )
    st.info(
        "Observational data: late orders also differ in region and season, so the odds ratio is an association "
        "after adjustment, not proof of causation. Reviews are self-selected."
    )

# ----------------------------------------------------------------------------------------- where
with tab_where:
    states = csv("state_summary")
    plat = float(kpi.late_rate)
    left, right = st.columns(2)
    with left:
        st.subheader("Late rate by customer state")
        chart = (
            alt.Chart(states)
            .mark_bar(color=RED)
            .encode(
                y=alt.Y("customer_state:N", sort="-x", title=None),
                x=alt.X("late_rate:Q", title="Late deliveries", axis=alt.Axis(format="%")),
                tooltip=[
                    "customer_state",
                    "orders",
                    alt.Tooltip("late_rate:Q", format=".1%"),
                    "avg_delivery_days",
                    "avg_score",
                ],
            )
        )
        rule = alt.Chart(pd.DataFrame({"x": [plat]})).mark_rule(color=GREY, strokeDash=[4, 4]).encode(x="x:Q")
        st.altair_chart((chart + rule).properties(height=520), width="stretch")
        st.caption("States with 300+ analysed orders. Dashed line is the platform average.")
    with right:
        st.subheader("Promise recalibration (estimate)")
        lever = res["levers"]["regional_promise_recalibration"]
        st.markdown(
            f"Adding a buffer of about **{lever['weighted_avg_buffer_days']:.1f} days** to the promised date in "
            f"{lever['states_affected']} slow states would have turned about **{lever['late_orders_avoided']:,.0f} late orders "
            f"({pct(lever['share_of_all_late_orders'], 0)} of all late orders)** into on-time ones: up to "
            f"{lever['unhappy_reviews_avoided_up_to']:,.0f} fewer 1-2 star reviews."
        )
        st.warning("Upper bound. Assumes a longer promise does not reduce conversion. Test it before shipping.")
        by_state = pd.DataFrame(lever["by_state"]).rename(
            columns={"buffer_days": "extra buffer (days)", "late_orders_avoided": "late orders avoided"}
        )
        st.dataframe(
            by_state, hide_index=True, column_config={"late_rate": st.column_config.NumberColumn(format="percent")}
        )

    st.subheader("Category x state hotspots")
    hot = csv("category_state_hotspots")
    c1, c2 = st.columns(2)
    min_orders = c1.slider("Minimum orders per cell", 50, 500, 100, step=25)
    cats = c2.multiselect("Categories", sorted(hot["category"].unique()))
    view = hot[hot["orders"] >= min_orders]
    if cats:
        view = view[view["category"].isin(cats)]
    st.dataframe(
        view.sort_values("late_rate", ascending=False).head(25),
        hide_index=True,
        column_config={"late_rate": st.column_config.NumberColumn(format="percent")},
    )

# --------------------------------------------------------------------------------------- sellers
with tab_sellers:
    sellers = csv("seller_scorecard")
    conc = res["seller_concentration"]
    st.markdown(
        f"Among {conc['eligible_sellers']:.0f} sellers with 30+ orders, the worst 10% by late rate "
        f"(late on {pct(conc['worst_decile_late_rate'], 0)} of orders versus {pct(conc['other_sellers_late_rate'], 0)} for the rest) "
        f"handle {pct(conc['worst_decile_share_of_orders'], 0)} of orders but cause {pct(conc['worst_decile_share_of_late_orders'], 0)} "
        "of late orders. Lateness is **not** mainly a handful of bad sellers; a seller-only programme has a limited ceiling."
    )
    c1, c2 = st.columns(2)
    min_s = c1.slider("Minimum analysed orders per seller", 10, 500, 30, step=10)
    states_f = c2.multiselect("Seller state", sorted(sellers["state"].dropna().unique()))
    sv = sellers[sellers["orders"] >= min_s]
    if states_f:
        sv = sv[sv["state"].isin(states_f)]
    st.caption(f"{len(sv):,} sellers shown")
    scatter = (
        alt.Chart(sv)
        .mark_circle(opacity=0.55, color=BLUE)
        .encode(
            x=alt.X("late_rate:Q", title="Late rate", axis=alt.Axis(format="%")),
            y=alt.Y("avg_score:Q", title="Average review score", scale=alt.Scale(zero=False)),
            size=alt.Size("orders:Q", legend=None, scale=alt.Scale(range=[20, 600])),
            tooltip=["seller_id", "state", "orders", alt.Tooltip("late_rate:Q", format=".1%"), "avg_score"],
        )
        .properties(height=380)
    )
    st.altair_chart(scatter, width="stretch")
    st.dataframe(
        sv.sort_values("late_rate", ascending=False)[
            ["seller_id", "state", "city", "orders", "late_rate", "avg_score", "low_review_rate", "gmv"]
        ].head(30),
        hide_index=True,
        column_config={
            "late_rate": st.column_config.NumberColumn(format="percent"),
            "low_review_rate": st.column_config.NumberColumn(format="percent"),
            "gmv": st.column_config.NumberColumn("GMV (R$)", format="%.0f"),
        },
    )

# ------------------------------------------------------------------------------------- customers
with tab_customers:
    ret = res["retention"]
    st.markdown(
        f"Only **{pct(ret['repeat_customer_rate'])}** of customers ever order twice, and in the first month after a "
        f"purchase only {pct(ret['avg_month1_retention'], 2)} of a cohort comes back. The marketplace is acquisition-driven."
    )
    rfm = csv("rfm_segments")
    st.dataframe(
        rfm,
        hide_index=True,
        column_config={
            "share_of_customers": st.column_config.NumberColumn(format="percent"),
            "share_of_revenue": st.column_config.NumberColumn(format="percent"),
            "revenue": st.column_config.NumberColumn("revenue (R$)", format="%.0f"),
        },
    )
    coh = csv("cohort_retention")
    coh = coh[(coh["months_since"] >= 1) & (coh["months_since"] <= 12)].copy()
    coh["retention_pct"] = coh["retention"] * 100
    heat = (
        alt.Chart(coh)
        .mark_rect()
        .encode(
            x=alt.X("months_since:O", title="Months since first purchase"),
            y=alt.Y("cohort_month:O", title="Acquisition cohort"),
            color=alt.Color("retention_pct:Q", title="% returning", scale=alt.Scale(scheme="blues", domain=[0, 1])),
            tooltip=["cohort_month", "months_since", "cohort_size", alt.Tooltip("retention_pct:Q", format=".2f")],
        )
        .properties(height=420)
    )
    st.altair_chart(heat, width="stretch")
    sc = res["reactivation_scenario"]
    st.caption(
        f"Scenario, not a forecast: winning back 1% of {sc['lapsed_high_value_customers']:,.0f} lapsed high-value customers "
        f"adds about R$ {sc['added_revenue']:,.0f} ({pct(sc['added_revenue_share_of_total'], 1)} of revenue). "
        "Recent cohorts have shorter observation windows."
    )

st.divider()
st.caption(
    "Data: Olist Brazilian E-Commerce Public Dataset (CC BY-NC-SA 4.0). Figures are descriptive and observational."
)
