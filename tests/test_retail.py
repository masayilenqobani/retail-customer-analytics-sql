import sqlite3

import numpy as np
import pandas as pd
import pytest

from retail.analytics import lift_at, rfm_segment, snapshot
from retail.etl import build_database, clean, is_merchandise, run_sql

COLUMNS = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
ROWS = [
    ("100", "85123A", "HEART HOLDER", 6, "2011-01-10 10:00", 2.5, 1, "United Kingdom"),
    ("100", "85123A", "HEART HOLDER", 6, "2011-01-10 10:00", 2.5, 1, "United Kingdom"),  # exact duplicate
    ("100", "POST", "POSTAGE", 1, "2011-01-10 10:00", 18.0, 1, "United Kingdom"),       # fee, not merchandise
    ("101", "22423", "CAKESTAND", 2, "2011-03-05 12:00", 12.75, 1, "United Kingdom"),
    ("C102", "22423", "CAKESTAND", -1, "2011-03-07 09:00", 12.75, 1, "United Kingdom"),  # return
    ("103", "22423", "CAKESTAND", 4, "2011-02-01 15:00", 12.75, 2, "France"),
    ("104", "22423", "CAKESTAND", 3, "2011-06-20 11:00", 12.75, 2, "France"),
    ("105", "21212", "CUPCAKE CASES", -50, "2011-02-02 08:00", 0.0, np.nan, "United Kingdom"),  # write-off
    ("A106", "B", "Adjust bad debt", 1, "2011-02-03 08:00", -500.0, np.nan, "United Kingdom"),
    ("107", "21212", "CUPCAKE CASES", 24, "2011-02-04 08:00", 0.55, np.nan, "United Kingdom"),  # guest order
]


@pytest.fixture()
def raw():
    df = pd.DataFrame(ROWS, columns=COLUMNS)
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"])
    return df


@pytest.fixture()
def con(raw, tmp_path):
    lines, _ = clean(raw)
    path = build_database(lines, tmp_path / "retail.db")
    connection = sqlite3.connect(path)
    yield connection
    connection.close()


def test_cleaning_rules_and_audit(raw):
    lines, audit = clean(raw)
    counts = dict(audit)
    assert counts["exact duplicate lines removed"] == 1
    assert counts["bad-debt adjustment lines removed (invoice 'A...')"] == 1
    assert counts["zero-price lines and stock write-offs removed"] == 1
    assert counts["lines kept"] == len(lines) == 7
    assert lines.loc[lines.Invoice == "C102", "is_cancellation"].item() == 1


def test_merchandise_codes():
    assert is_merchandise("85123A") and is_merchandise("22423")
    assert not is_merchandise("POST") and not is_merchandise("gift_0001_20") and not is_merchandise("BANK CHARGES")


def test_database_constraints_and_counts(con):
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("customers", "products", "invoices", "invoice_lines")}
    assert counts == {"customers": 2, "products": 4, "invoices": 6, "invoice_lines": 7}
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO invoice_lines (invoice_no, stock_code, quantity, unit_price) VALUES ('100', '22423', 1, 0)")


def test_rfm_values(con):
    rfm = run_sql(con, "rfm", snapshot="2011-07-01").set_index("customer_id")
    assert rfm.loc[1, "recency_days"] == 117          # last order 5 Mar 2011 12:00
    assert rfm.loc[1, "frequency"] == 2               # the return does not count as an order
    assert rfm.loc[1, "monetary"] == pytest.approx(15.0 + 25.5 - 12.75)
    assert rfm.loc[2, "monetary"] == pytest.approx(51.0 + 38.25)


def test_cohort_retention_starts_at_100_percent(con):
    cohorts = run_sql(con, "cohort_retention")
    assert (cohorts.loc[cohorts.months_since_first == 0, "retention"] == 1.0).all()


def test_churn_label_uses_only_the_window_after_the_cutoff(con):
    snap = snapshot(con, "2011-06-01").set_index("customer_id")
    assert snap.loc[1, "churned"] == 1    # no order between 1 Jun and 30 Aug 2011
    assert snap.loc[2, "churned"] == 0    # ordered on 20 Jun 2011
    assert snap.loc[2, "orders"] == 1     # the June order is after the cutoff, so it is not a feature


def test_segments_and_lift():
    assert rfm_segment(5, 5) == "Champions"
    assert rfm_segment(2, 4) == "At risk"
    assert rfm_segment(1, 1) == "Hibernating"
    captured, lift = lift_at(np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0]), np.arange(10)[::-1], 0.2)
    assert captured == 1.0 and lift == 5.0
