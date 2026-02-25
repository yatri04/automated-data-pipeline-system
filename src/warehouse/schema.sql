-- schema.sql
-- Warehouse schema for the Automated Data Pipeline System (ADPS)
-- Database: SQLite (warehouse.db)
--
-- This file is the canonical DDL reference.
-- The same DDL is applied programmatically by load.py via SQLAlchemy.

-- ---------------------------------------------------------------------------
-- Fact Table: fact_transactions
-- ---------------------------------------------------------------------------
-- Stores one row per financial transaction loaded from the cleaned dataset.
-- Loaded fresh on every pipeline run (replace mode).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,  -- surrogate key
    transaction_id  TEXT,                               -- source identifier
    date            TEXT,                               -- ISO 8601 date string
    amount          REAL,                               -- transaction value
    category        TEXT,                               -- merchant / spend category
    is_large_txn    INTEGER,                            -- 1 = amount > 5000, 0 otherwise
    _source_file    TEXT,                               -- traceability: origin CSV filename
    _loaded_at      TEXT DEFAULT (datetime('now'))      -- UTC load timestamp
);
