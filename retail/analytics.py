"""Customer segmentation and churn modelling on top of the SQL layer."""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .etl import run_sql

SEGMENT_ORDER = ["Champions", "Loyal", "New and promising", "Needs attention", "At risk", "Hibernating"]


def rfm_segment(r: int, f: int) -> str:
    """Map recency and frequency scores (1-5) to a named segment."""
    if r >= 4 and f >= 4:
        return "Champions"
    if r >= 3 and f >= 3:
        return "Loyal"
    if r >= 4:
        return "New and promising"
    if r == 3:
        return "Needs attention"
    if f >= 3:
        return "At risk"
    return "Hibernating"


def segment_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    rfm = rfm.assign(segment=[rfm_segment(r, f) for r, f in zip(rfm.r_score, rfm.f_score)])
    out = (rfm.groupby("segment")
           .agg(customers=("customer_id", "size"), revenue=("monetary", "sum"),
                median_recency_days=("recency_days", "median"), median_orders=("frequency", "median"))
           .reindex(SEGMENT_ORDER))
    out["share_of_customers_pct"] = 100 * out.customers / out.customers.sum()
    out["share_of_revenue_pct"] = 100 * out.revenue / out.revenue.sum()
    return out.round(1)


FEATURES = ["recency_days", "tenure_days", "orders", "log_gross_value", "log_avg_order_value",
            "avg_products_per_order", "orders_last_90d", "log_value_last_90d", "log_value_prev_90d",
            "return_ratio", "is_uk", "orders_per_month", "value_trend", "overdue_ratio"]


def snapshot(con: sqlite3.Connection, cutoff: str, horizon_days: int = 90) -> pd.DataFrame:
    """Features from data before `cutoff` and the churn label from the following `horizon_days`.

    Churned = active in the year before the cutoff but no order in the horizon window.
    """
    df = run_sql(con, "churn_features", cutoff=cutoff)
    active = set(run_sql(con, "active_customers", cutoff=cutoff, days=horizon_days).customer_id)
    df["churned"] = (~df.customer_id.isin(active)).astype(int)
    df["cutoff"] = cutoff
    for col in ("gross_value", "avg_order_value", "value_last_90d", "value_prev_90d"):
        df["log_" + col] = np.log1p(df[col].clip(lower=0))
    df["return_ratio"] = df["return_ratio"].clip(0, 1)
    df["orders_per_month"] = df.orders / np.maximum(df.tenure_days / 30.4, 1.0)
    df["value_trend"] = (df.value_last_90d - df.value_prev_90d) / (df.value_last_90d + df.value_prev_90d + 1.0)
    gap = df.tenure_days / np.maximum(df.orders - 1, 1)
    df["overdue_ratio"] = np.minimum(df.recency_days / np.maximum(gap, 1.0), 50)
    return df


def churn_models(seed: int = 0) -> dict:
    return {
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)),
        "Gradient boosting": HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300, max_leaf_nodes=15,
                                                            l2_regularization=1.0, early_stopping=False,
                                                            random_state=seed),
    }


def lift_at(y_true, scores, fraction: float) -> tuple[float, float]:
    """(share of churners captured, lift) when contacting the top `fraction` of customers by score."""
    y_true = np.asarray(y_true)
    k = int(np.ceil(fraction * len(y_true)))
    top = np.argsort(-np.asarray(scores), kind="stable")[:k]
    captured = y_true[top].sum() / y_true.sum()
    return float(captured), float(captured / fraction)


def evaluate(y_true, scores, value=None) -> dict:
    out = {"roc_auc": roc_auc_score(y_true, scores), "pr_auc": average_precision_score(y_true, scores)}
    for frac in (0.1, 0.2):
        captured, lift = lift_at(y_true, scores, frac)
        out[f"captured_top{int(100 * frac)}"] = captured
        out[f"lift_top{int(100 * frac)}"] = lift
    if value is not None:
        k = int(np.ceil(0.2 * len(y_true)))
        top = np.argsort(-np.asarray(scores), kind="stable")[:k]
        v = np.asarray(value) * np.asarray(y_true)
        out["churned_value_captured_top20"] = float(v[top].sum() / v.sum())
    if np.all((np.asarray(scores) >= 0) & (np.asarray(scores) <= 1)):
        out["brier"] = brier_score_loss(y_true, scores)
    return {k: round(float(v), 4) for k, v in out.items()}
