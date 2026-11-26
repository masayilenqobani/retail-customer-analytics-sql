"""Clean the raw transaction lines and load them into a normalised SQLite database."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
DB_PATH = ROOT / "data" / "retail.db"

# Stock codes that are fees, postage, vouchers or manual adjustments rather than products.
NON_MERCHANDISE = {"POST", "DOT", "M", "m", "C2", "D", "S", "B", "BANK CHARGES", "ADJUST", "ADJUST2",
                   "AMAZONFEE", "CRUK", "PADS"}
NON_MERCHANDISE_PREFIXES = ("gift_", "TEST")


def is_merchandise(code: str) -> bool:
    return code not in NON_MERCHANDISE and not code.startswith(NON_MERCHANDISE_PREFIXES)


def read_raw(csv_path: Path) -> pd.DataFrame:
    return pd.read_csv(csv_path, dtype={"Invoice": str, "StockCode": str, "Description": str, "Country": str},
                       parse_dates=["InvoiceDate"])


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[tuple[str, int]]]:
    """Apply the cleaning rules and return the kept lines plus a step-by-step audit."""
    audit = [("raw invoice lines", len(raw))]
    df = raw.drop_duplicates()
    audit.append(("exact duplicate lines removed", len(raw) - len(df)))

    adjustment = df["Invoice"].str.startswith("A")
    df = df[~adjustment]
    audit.append(("bad-debt adjustment lines removed (invoice 'A...')", int(adjustment.sum())))

    cancel = df["Invoice"].str.startswith("C")
    invalid = (df["Price"] <= 0) | (df["Quantity"] == 0) | (~cancel & (df["Quantity"] < 0))
    df = df[~invalid].copy()
    audit.append(("zero-price lines and stock write-offs removed", int(invalid.sum())))

    df["is_cancellation"] = df["Invoice"].str.startswith("C").astype(int)
    df["Customer ID"] = df["Customer ID"].astype("Int64")
    df["StockCode"] = df["StockCode"].str.strip()
    audit.append(("lines kept", len(df)))
    audit.append(("  of which cancellation (return) lines", int(df["is_cancellation"].sum())))
    audit.append(("  of which lines without a customer ID", int(df["Customer ID"].isna().sum())))
    audit.append(("  of which fee / postage / voucher lines", int((~df["StockCode"].map(is_merchandise)).sum())))
    return df, audit


def _mode(s: pd.Series):
    m = s.dropna().mode()
    return m.iloc[0] if len(m) else None


def to_tables(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    with_customer = df.dropna(subset=["Customer ID"])
    customers = (with_customer.groupby("Customer ID")["Country"].agg(_mode)
                 .rename("country").rename_axis("customer_id").reset_index())

    products = (df.groupby("StockCode")["Description"].agg(_mode).rename("description")
                .rename_axis("stock_code").reset_index())
    products["is_merchandise"] = products["stock_code"].map(is_merchandise).astype(int)

    invoices = (df.groupby("Invoice")
                .agg(customer_id=("Customer ID", "first"), invoice_date=("InvoiceDate", "min"),
                     country=("Country", _mode), is_cancellation=("is_cancellation", "max"))
                .rename_axis("invoice_no").reset_index())
    invoices["invoice_date"] = invoices["invoice_date"].dt.strftime("%Y-%m-%d %H:%M:%S")

    lines = df.rename(columns={"Invoice": "invoice_no", "StockCode": "stock_code",
                               "Quantity": "quantity", "Price": "unit_price"})[
        ["invoice_no", "stock_code", "quantity", "unit_price"]]
    return {"customers": customers, "products": products, "invoices": invoices, "invoice_lines": lines}


def build_database(df: pd.DataFrame, db_path: Path = DB_PATH) -> Path:
    """Create the schema and load the cleaned data (replaces any existing database)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    tables = to_tables(df)
    with sqlite3.connect(db_path) as con:
        con.executescript((SQL_DIR / "schema.sql").read_text())
        for name in ("customers", "products", "invoices", "invoice_lines"):
            tables[name].to_sql(name, con, if_exists="append", index=False, chunksize=50_000)
        problems = con.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise RuntimeError(f"Foreign key violations: {problems[:5]}")
        con.execute("ANALYZE")
    return db_path


def run_sql(con: sqlite3.Connection, name: str, **params) -> pd.DataFrame:
    """Run one of the .sql files in sql/ with named parameters."""
    return pd.read_sql_query((SQL_DIR / f"{name}.sql").read_text(), con, params=params)
