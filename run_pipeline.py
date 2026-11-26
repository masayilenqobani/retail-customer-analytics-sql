"""End-to-end study: download -> clean -> SQLite -> SQL analytics -> segments -> churn model."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pandas as pd

from retail import plots
from retail.analytics import FEATURES, churn_models, evaluate, segment_summary, snapshot
from retail.data import convert_to_csv, download
from retail.etl import DB_PATH, build_database, clean, read_raw, run_sql

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
TRAIN_CUTOFFS = ["2010-06-01", "2010-09-01", "2010-12-01", "2011-03-01"]
VALIDATION_CUTOFF = "2011-06-01"
TEST_CUTOFF = "2011-09-01"
SNAPSHOT_DATE = "2011-12-10"


def main() -> None:
    t0 = time.time()
    FIGURES.mkdir(parents=True, exist_ok=True)

    # 1. Extract, clean and load.
    raw = read_raw(convert_to_csv(download()))
    lines, audit = clean(raw)
    del raw
    build_database(lines)
    del lines
    pd.DataFrame(audit, columns=["step", "rows"]).to_csv(RESULTS / "data_quality.csv", index=False)
    for step, n in audit:
        print(f"{step:55s} {n:>10,}")
    con = sqlite3.connect(DB_PATH)
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("customers", "products", "invoices", "invoice_lines")}
    print(counts)

    # 2. SQL analytics.
    kpis = run_sql(con, "monthly_kpis")
    cohorts = run_sql(con, "cohort_retention")
    rfm = run_sql(con, "rfm", snapshot=SNAPSHOT_DATE)
    conc = run_sql(con, "concentration")
    products = run_sql(con, "top_products")
    countries = run_sql(con, "country_summary")
    for name, df in [("monthly_kpis", kpis), ("cohort_retention", cohorts), ("top_products", products),
                     ("country_summary", countries)]:
        df.to_csv(RESULTS / f"{name}.csv", index=False)
    seg = segment_summary(rfm)
    seg.to_csv(RESULTS / "rfm_segments.csv")
    print(seg.to_string())

    full_years = kpis[kpis.month.between("2009-12", "2011-11")]
    y1 = full_years[full_years.month <= "2010-11"].net_revenue.sum()
    y2 = full_years[full_years.month >= "2010-12"].net_revenue.sum()
    retention = cohorts[cohorts.cohort.between("2010-01", "2010-12")]
    month3 = retention[retention.months_since_first == 3].retention.mean()
    month12 = retention[retention.months_since_first == 12].retention.mean()
    share_at = {p: float(conc.loc[(conc.share_of_customers - p / 100).abs().idxmin(), "share_of_revenue"]) for p in (1, 10, 20)}
    facts = {
        "net_revenue_dec2009_nov2010": round(y1, 0), "net_revenue_dec2010_nov2011": round(y2, 0),
        "growth_pct": round(100 * (y2 / y1 - 1), 1),
        "returns_pct_of_gross": round(100 * kpis.returns.sum() / kpis.gross_sales.sum(), 2),
        "peak_month": kpis.loc[kpis.net_revenue.idxmax(), "month"],
        "uk_share_of_revenue_pct": float(countries.loc[countries.country == "United Kingdom", "share_of_revenue_pct"].iloc[0]),
        "countries": int(len(countries)),
        "cohorts_2010_mean_retention_month3_pct": round(100 * month3, 1),
        "cohorts_2010_mean_retention_month12_pct": round(100 * month12, 1),
        "revenue_share_top_customers": {f"top_{k}pct": round(100 * v, 1) for k, v in share_at.items()},
    }
    print(facts)

    plots.monthly_overview(kpis, FIGURES / "monthly_overview.png")
    plots.cohort_heatmap(cohorts, FIGURES / "cohort_retention.png")
    plots.segments(seg, FIGURES / "rfm_segments.png")
    plots.concentration(conc, FIGURES / "revenue_concentration.png")

    # 3. Churn model: train on earlier snapshots, choose on a later one, test on the latest.
    snaps = {c: snapshot(con, c) for c in TRAIN_CUTOFFS + [VALIDATION_CUTOFF, TEST_CUTOFF]}
    snap_table = pd.DataFrame([{"cutoff": c, "customers": len(s), "churn_rate_pct": round(100 * s.churned.mean(), 1)}
                               for c, s in snaps.items()])
    snap_table.to_csv(RESULTS / "churn_snapshots.csv", index=False)
    print(snap_table.to_string(index=False))
    train = pd.concat([snaps[c] for c in TRAIN_CUTOFFS])
    valid, test = snaps[VALIDATION_CUTOFF], snaps[TEST_CUTOFF]

    validation = {}
    for name, model in churn_models().items():
        model.fit(train[FEATURES], train.churned)
        validation[name] = evaluate(valid.churned, model.predict_proba(valid[FEATURES])[:, 1])
    validation["Recency only (baseline)"] = evaluate(valid.churned, valid.recency_days)
    selected = max((n for n in validation if "baseline" not in n), key=lambda n: validation[n]["pr_auc"])
    print("Validation:", validation, "-> selected", selected)

    final_train = pd.concat([train, valid])
    test_scores, test_metrics = {}, {}
    for name, model in churn_models().items():
        model.fit(final_train[FEATURES], final_train.churned)
        test_scores[name] = model.predict_proba(test[FEATURES])[:, 1]
        test_metrics[name] = evaluate(test.churned, test_scores[name], value=test.gross_value)
    test_scores["Recency only (baseline)"] = test.recency_days.to_numpy()
    test_metrics["Recency only (baseline)"] = evaluate(test.churned, test.recency_days, value=test.gross_value)
    # Rank by expected revenue at risk (churn probability x customer value) instead of probability alone.
    at_risk = test_scores[selected] * test.gross_value.to_numpy()
    test_metrics[f"{selected}, ranked by value at risk"] = evaluate(test.churned, at_risk, value=test.gross_value)
    metrics_table = pd.DataFrame(test_metrics).T
    metrics_table.to_csv(RESULTS / "churn_test_metrics.csv")
    print(metrics_table.to_string())
    plots.churn_charts(test.churned, test_scores, FIGURES / "churn_model.png")

    if selected == "Logistic regression":
        lr = churn_models()["Logistic regression"].fit(final_train[FEATURES], final_train.churned)
        coefs = pd.Series(lr[-1].coef_.ravel(), index=FEATURES).sort_values()
        coefs.round(3).to_csv(RESULTS / "churn_coefficients.csv", header=["standardised_coefficient"])

    summary = {"row_counts": counts, "data_quality": audit, "facts": facts,
               "segments": seg.reset_index().to_dict(orient="records"),
               "churn": {"train_cutoffs": TRAIN_CUTOFFS, "validation_cutoff": VALIDATION_CUTOFF,
                         "test_cutoff": TEST_CUTOFF, "horizon_days": 90, "snapshots": snap_table.to_dict(orient="records"),
                         "validation": validation, "selected": selected, "test": test_metrics},
               "runtime_s": round(time.time() - t0, 1)}
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(f"Done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
