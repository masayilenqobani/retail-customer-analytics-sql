"""Download the UCI Online Retail II dataset and convert it to CSV.

The source is a two-sheet Excel workbook (about 1.07 million invoice lines,
December 2009 to December 2011). The workbook is streamed row by row so the
conversion runs in little memory.
"""
from __future__ import annotations

import csv
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_DIR = DATA_DIR / "raw"
CSV_PATH = RAW_DIR / "online_retail_II.csv"
COLUMNS = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]


def download(raw_dir: Path = RAW_DIR) -> Path:
    """Fetch the workbook from the UCI repository (skipped if already present)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    xlsx = raw_dir / "online_retail_II.xlsx"
    if xlsx.exists():
        return xlsx
    with urllib.request.urlopen(URL, timeout=600) as resp:
        payload = resp.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".xlsx"))
        xlsx.write_bytes(archive.read(name))
    return xlsx


def convert_to_csv(xlsx: Path, out: Path = CSV_PATH) -> Path:
    """Stream both sheets of the workbook into one CSV file."""
    from openpyxl import load_workbook

    if out.exists():
        return out
    workbook = load_workbook(xlsx, read_only=True, data_only=True)
    tmp = out.with_suffix(".tmp")
    rows = 0
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(COLUMNS)
        for sheet in workbook.worksheets:
            iterator = sheet.iter_rows(values_only=True)
            header = [str(h).strip() if h is not None else "" for h in next(iterator)]
            if header != COLUMNS:
                raise ValueError(f"Unexpected header in sheet {sheet.title}: {header}")
            for row in iterator:
                if row is None or all(v is None for v in row):
                    continue
                values = list(row)
                if hasattr(values[4], "isoformat"):
                    values[4] = values[4].isoformat(sep=" ")
                writer.writerow(values)
                rows += 1
    workbook.close()
    tmp.replace(out)
    print(f"Wrote {rows:,} rows to {out}")
    return out


if __name__ == "__main__":
    convert_to_csv(download())
