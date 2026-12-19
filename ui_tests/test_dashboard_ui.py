"""End-to-end UI tests for the Streamlit dashboard, run in a real (headless) Chrome with Selenium.

Expected values are computed from the committed snapshot (reports/), so a test fails when the page disagrees with the data
and not when the data is legitimately refreshed.
"""

from __future__ import annotations

import pytest

from ui_tests import expected as exp

TABS = ["Overview", "Delivery vs satisfaction", "Where it happens", "Sellers", "Customers"]
RES = exp.results()
KPI = exp.snapshot("kpis").iloc[0]
SELLERS = exp.snapshot("seller_scorecard")
MIN_ORDERS = "Minimum analysed orders per seller"


# -- page shell ---------------------------------------------------------------------------------------------------
def test_window_title_and_heading(page):
    assert page.window_title == "Olist: delivery and satisfaction"
    assert page.heading == "Why do Olist customers leave bad reviews?"


def test_header_caption_reports_dataset_size(page):
    caption = page.captions()[0]
    assert f"{int(KPI.orders):,} orders" in caption
    assert f"{int(KPI.analyzable_orders):,} delivered orders with a review" in caption
    assert RES["dataset"]["first_month"] in caption and RES["dataset"]["last_month"] in caption


def test_kpi_cards_match_the_snapshot(page):
    assert page.kpis() == {
        "Late deliveries": exp.pct(KPI.late_rate),
        "Average review score": f"{KPI.avg_review_score:.2f} / 5",
        "1-2 star reviews that are late orders": exp.pct(KPI.late_share_of_low_reviews, 0),
        "Customers who buy again": exp.pct(KPI.repeat_customer_rate),
    }


def test_tabs_are_present_in_order(page):
    assert page.tab_names() == TABS


def test_footer_credits_the_dataset(page):
    assert "Olist Brazilian E-Commerce Public Dataset" in page.page_text()


# -- every tab renders ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("tab", TABS)
def test_each_tab_renders_data_without_errors(page, tab):
    page.open_tab(tab)
    page.wait(lambda d: page.charts() + page.tables() > 0, f"'{tab}' rendered neither a chart nor a table")
    assert not page.has_exception(), f"'{tab}' shows a Streamlit error box"


def test_overview_text_quotes_the_computed_scores(page):
    lv = RES["late_vs_on_time"]
    text = page.page_text()
    assert (
        f"Late orders score {lv['mean_score_late']:.2f} on average, on-time orders {lv['mean_score_on_time']:.2f}."
        in text
    )


def test_odds_ratio_matches_the_model(page):
    page.open_tab("Delivery vs satisfaction")
    model = RES["logistic_model"]["late_binary"]
    page.wait(lambda d: f"{model['odds_ratio']:.1f}x" in page.page_text(), "the adjusted odds ratio is not shown")
    text = page.page_text()
    assert f"95% CI {model['ci95_low']:.1f} to {model['ci95_high']:.1f}" in text
    assert "association" in text and "not proof of causation" in text  # the caveat must stay visible next to the number


def test_where_tab_shows_the_lever_estimate_with_its_warning(page):
    page.open_tab("Where it happens")
    lever = RES["levers"]["regional_promise_recalibration"]
    page.wait(lambda d: f"{lever['late_orders_avoided']:,.0f}" in page.page_text(), "lever estimate missing")
    assert "Upper bound" in page.page_text()


# -- interaction: the sellers filters --------------------------------------------------------------------------------
def test_sellers_default_count_matches_the_data(page):
    page.open_tab("Sellers")
    assert page.sellers_shown(len(SELLERS[SELLERS.orders >= 30])) == int((SELLERS.orders >= 30).sum())


@pytest.mark.parametrize("min_orders", [10, 50, 120, 300])
def test_min_orders_slider_filters_sellers(page, min_orders):
    page.open_tab("Sellers")
    page.set_slider(MIN_ORDERS, min_orders)
    assert page.sellers_shown(int((SELLERS.orders >= min_orders).sum())) == int((SELLERS.orders >= min_orders).sum())


def test_state_filter_combines_with_the_slider(page):
    page.open_tab("Sellers")
    page.set_slider(MIN_ORDERS, 50)
    page.choose("Seller state", "SP")
    want = int(((SELLERS.orders >= 50) & (SELLERS.state == "SP")).sum())
    assert want > 0
    assert page.sellers_shown(want) == want
    assert not page.has_exception()


def test_slider_at_the_extreme_does_not_break_the_page(page):
    page.open_tab("Sellers")
    page.set_slider(MIN_ORDERS, 500)
    assert page.sellers_shown(int((SELLERS.orders >= 500).sum())) >= 0
    assert not page.has_exception()


def test_hotspot_slider_on_the_where_tab_survives_the_maximum(page):
    page.open_tab("Where it happens")
    page.set_slider("Minimum orders per cell", 500)
    assert not page.has_exception()
    assert page.tables() >= 1


# -- robustness -----------------------------------------------------------------------------------------------------
def test_no_severe_browser_console_errors(page, driver):
    for tab in TABS:
        page.open_tab(tab)
    severe = [e["message"] for e in driver.get_log("browser") if e["level"] == "SEVERE"]
    severe = [m for m in severe if "favicon" not in m]  # a missing favicon is not an application error
    assert not severe, severe[:3]


def test_phone_width_layout_is_usable(driver, page):
    driver.set_window_size(390, 900)
    page.wait(
        lambda d: page.horizontal_overflow() <= 1, f"page overflows horizontally by {page.horizontal_overflow()}px"
    )
    assert page.heading == "Why do Olist customers leave bad reviews?"
    assert len(page.kpis()) == 4
