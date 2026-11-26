-- Normalised schema for the Online Retail II transactions (SQLite; also valid MySQL with minor type changes)
PRAGMA foreign_keys = ON;

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    country     TEXT    NOT NULL
);

CREATE TABLE products (
    stock_code     TEXT    PRIMARY KEY,
    description    TEXT,
    is_merchandise INTEGER NOT NULL CHECK (is_merchandise IN (0, 1))
);

CREATE TABLE invoices (
    invoice_no      TEXT    PRIMARY KEY,
    customer_id     INTEGER REFERENCES customers (customer_id),
    invoice_date    TEXT    NOT NULL,
    country         TEXT    NOT NULL,
    is_cancellation INTEGER NOT NULL CHECK (is_cancellation IN (0, 1))
);

CREATE TABLE invoice_lines (
    line_id    INTEGER PRIMARY KEY,
    invoice_no TEXT    NOT NULL REFERENCES invoices (invoice_no),
    stock_code TEXT    NOT NULL REFERENCES products (stock_code),
    quantity   INTEGER NOT NULL CHECK (quantity <> 0),
    unit_price REAL    NOT NULL CHECK (unit_price > 0)
);

CREATE INDEX idx_invoices_customer ON invoices (customer_id);
CREATE INDEX idx_invoices_date ON invoices (invoice_date);
CREATE INDEX idx_lines_invoice ON invoice_lines (invoice_no);
CREATE INDEX idx_lines_stock ON invoice_lines (stock_code);
