"""Command-line entry point.

python -m olist.pipeline build    # raw CSVs -> SQLite (+ data-quality report)
python -m olist.pipeline analyze  # SQLite -> results.json, figures, dashboard snapshot
python -m olist.pipeline all
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

from . import figures, stats
from .db import build_database, write_quality_report
from .queries import QUERIES, analysis_frame, run_query

DEFAULT_RAW, DEFAULT_DB, DEFAULT_OUT = Path("data/raw"), Path("data/olist.db"), Path("reports")


def _round(obj: object, nd: int = 4) -> object:
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v, nd) for v in obj]
    if isinstance(obj, float):
        return round(obj, nd)
    return obj


def analyze(db_path: Path, out_dir: Path) -> dict[str, object]:
    conn = sqlite3.connect(db_path)
    df = analysis_frame(conn)
    tables = {name: run_query(conn, name) for name in QUERIES}
    # The dashboard offers a wider view than the headline analysis: smaller thresholds.
    snapshot = {
        "delay_vs_satisfaction": tables["delay_vs_satisfaction"],
        "monthly_trend": tables["monthly_trend"],
        "seller_scorecard": tables["seller_scorecard"],
        "category_state_hotspots": run_query(conn, "category_state_hotspots", min_orders=50),
        "cohort_retention": tables["cohort_retention"],
        "rfm_segments": tables["rfm_segments"],
        "state_summary": stats.state_summary(df),
    }
    totals = conn.execute(
        "SELECT COUNT(*), SUM(analyzable), ROUND(SUM(COALESCE(items_value, 0)), 2), MIN(purchase_month), MAX(purchase_month) FROM order_facts"
    ).fetchone()
    conn.close()

    scorecard, cohorts, rfm = tables["seller_scorecard"], tables["cohort_retention"], tables["rfm_segments"]
    concentration = stats.seller_concentration(scorecard)
    peaks = stats.peak_lateness(df)

    results = {
        "dataset": {
            "orders": int(totals[0]),
            "analyzable_orders": int(totals[1]),
            "analyzable_definition": "delivered, with a recorded delivery date and a review",
            "items_gmv_brl": float(totals[2]),
            "first_month": totals[3],
            "last_month": totals[4],
        },
        "headline": {
            "late_rate": float(df["is_late"].mean()),
            "avg_review_score": float(df["review_score"].mean()),
            **stats.late_share_of_unhappy(df),
        },
        "late_vs_on_time": stats.compare_scores(df),
        "dose_response_table": tables["delay_vs_satisfaction"].to_dict("records"),
        "logistic_model": stats.low_review_model(df),
        "promise_padding": stats.promise_padding(df),
        "peak_lateness": peaks,
        "levers": {
            "regional_promise_recalibration": stats.promise_recalibration(df),
            "seller_improvement": stats.counterfactual_uplift(df, scorecard),
        },
        "seller_concentration": concentration,
        "retention": stats.retention_summary(cohorts, rfm),
        "reactivation_scenario": stats.reactivation_scenario(rfm),
        "rfm_segments": rfm.to_dict("records"),
    }
    results = _round(results)  # type: ignore[assignment]

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")

    snap_dir = out_dir / "snapshot"
    snap_dir.mkdir(exist_ok=True)
    for name, table in snapshot.items():
        table.to_csv(snap_dir / f"{name}.csv", index=False)
    kpis = {
        "orders": results["dataset"]["orders"],  # type: ignore[index]
        "analyzable_orders": results["dataset"]["analyzable_orders"],  # type: ignore[index]
        "late_rate": results["headline"]["late_rate"],  # type: ignore[index]
        "avg_review_score": results["headline"]["avg_review_score"],  # type: ignore[index]
        "late_share_of_low_reviews": results["headline"]["late_share_of_low_reviews"],  # type: ignore[index]
        "repeat_customer_rate": results["retention"]["repeat_customer_rate"],  # type: ignore[index]
    }
    pd.DataFrame([kpis]).to_csv(snap_dir / "kpis.csv", index=False)

    fig_dir = out_dir / "figures"
    figures.delay_vs_score(tables["delay_vs_satisfaction"], fig_dir)
    figures.monthly_trend(tables["monthly_trend"], fig_dir, peaks["peak_months"])  # type: ignore[arg-type]
    figures.state_late_rate(snapshot["state_summary"], float(df["is_late"].mean()), fig_dir)
    figures.seller_late_distribution(
        scorecard, fig_dir, concentration["worst_decile_late_rate_min"], concentration["median_seller_late_rate"]
    )
    figures.cohort_heatmap(cohorts, fig_dir)
    return results


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="olist.pipeline", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["build", "analyze", "all"])
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW, help="folder with the Kaggle CSVs")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite file to write/read")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="reports folder")
    parser.add_argument(
        "--lenient", action="store_true", help="skip the official row-count check (for samples and tests)"
    )
    args = parser.parse_args(argv)

    if args.command in ("build", "all"):
        report = build_database(args.raw, args.db, strict=not args.lenient)
        write_quality_report(report, args.out / "data_quality.json")
        print(f"Built {args.db} ({sum(report['row_counts'].values()):,} rows loaded); data-quality report written.")  # type: ignore[union-attr]
    if args.command in ("analyze", "all"):
        res = analyze(args.db, args.out)
        h = res["headline"]
        print(
            f"Analysed {res['dataset']['analyzable_orders']:,} orders. Late rate {h['late_rate']:.1%}, "  # type: ignore[index]
            f"avg score {h['avg_review_score']:.2f}. Results in {args.out}/results.json"  # type: ignore[index]
        )


if __name__ == "__main__":
    main()
