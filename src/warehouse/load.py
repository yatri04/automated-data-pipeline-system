"""
load.py
-------
Warehouse loading layer for the Automated Data Pipeline System (ADPS).

Responsibilities:
  - Create a SQLAlchemy engine connected to the local SQLite warehouse
  - Ensure the fact_transactions table exists (CREATE TABLE IF NOT EXISTS)
  - Load a cleaned Pandas DataFrame into fact_transactions (replace mode)
  - Log connection success, table creation, and row counts
  - Raise clear errors on connection or load failures

No transformation or quality logic lives here.
"""

import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("adps.warehouse")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]

# SQLite warehouse
WAREHOUSE_DB_PATH: Path = _PROJECT_ROOT / "warehouse.db"
WAREHOUSE_URL: str = f"sqlite:///{WAREHOUSE_DB_PATH}"

# Default source for cleaned data (mirrors transform.py's output)
CLEANED_OUTPUT_PATH: Path = _PROJECT_ROOT / "data" / "processed" / "cleaned.csv"

# Target table
FACT_TABLE_NAME: str = "fact_transactions"

# DDL — kept minimal; SQLAlchemy/SQLite adds columns dynamically via to_sql
_CREATE_FACT_TABLE_DDL: str = f"""
CREATE TABLE IF NOT EXISTS {FACT_TABLE_NAME} (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id  TEXT,
    date            TEXT,
    amount          REAL,
    category        TEXT,
    is_large_txn    INTEGER,          -- boolean stored as 0/1
    _source_file    TEXT,
    _loaded_at      TEXT DEFAULT (datetime('now'))
);
"""


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------

def get_engine(db_url: str = WAREHOUSE_URL) -> Engine:
    """
    Create and return a SQLAlchemy engine for the SQLite warehouse.

    Parameters
    ----------
    db_url : str, optional
        SQLAlchemy connection URL (default: ``sqlite:///warehouse.db``).

    Returns
    -------
    sqlalchemy.engine.Engine
        Connected engine instance.

    Raises
    ------
    RuntimeError
        If the engine cannot be created or a test connection fails.
    """
    try:
        engine = create_engine(db_url, echo=False)
        # Verify connectivity with a lightweight ping
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info(
            "Database connection established. URL: %s",
            db_url.replace(str(_PROJECT_ROOT), "<project_root>"),
        )
        return engine
    except SQLAlchemyError as exc:
        logger.error("Failed to connect to database '%s': %s", db_url, exc)
        raise RuntimeError(f"Database connection failed: {exc}") from exc


def create_tables(engine: Engine) -> None:
    """
    Ensure the ``fact_transactions`` table exists in the warehouse.

    Uses ``CREATE TABLE IF NOT EXISTS`` so it is idempotent and safe to
    call on every pipeline run.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Active SQLAlchemy engine.

    Raises
    ------
    RuntimeError
        If the DDL statement fails.
    """
    try:
        with engine.begin() as conn:
            conn.execute(text(_CREATE_FACT_TABLE_DDL))
        logger.info("Table '%s' verified / created successfully.", FACT_TABLE_NAME)
    except SQLAlchemyError as exc:
        logger.error("Failed to create table '%s': %s", FACT_TABLE_NAME, exc)
        raise RuntimeError(f"Table creation failed: {exc}") from exc


def load_to_fact(df: pd.DataFrame, engine: Engine) -> int:
    """
    Load *df* into the ``fact_transactions`` table using **replace** mode.

    Using ``if_exists="replace"`` drops and recreates the table on each run,
    giving a clean, idempotent load without duplicate accumulation.

    Parameters
    ----------
    df : pd.DataFrame
        Cleaned DataFrame (output of the transformation layer).
    engine : sqlalchemy.engine.Engine
        Active SQLAlchemy engine pointing at the warehouse.

    Returns
    -------
    int
        Number of rows loaded into the database.

    Raises
    ------
    RuntimeError
        If the load operation fails.
    """
    if df.empty:
        logger.warning(
            "DataFrame is empty — nothing loaded into '%s'.", FACT_TABLE_NAME
        )
        return 0

    try:
        rows_loaded = df.to_sql(
            name=FACT_TABLE_NAME,
            con=engine,
            if_exists="replace",   # drop + recreate for a clean load
            index=False,
            method="multi",        # batch inserts for better performance
        )
        # to_sql returns None on some older pandas; fall back to len(df)
        rows_loaded = rows_loaded if rows_loaded is not None else len(df)
        logger.info(
            "Loaded %d row(s) into table '%s'.", rows_loaded, FACT_TABLE_NAME
        )
        return int(rows_loaded)
    except SQLAlchemyError as exc:
        logger.error(
            "Failed to load data into '%s': %s", FACT_TABLE_NAME, exc
        )
        raise RuntimeError(f"Data load failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def load(
    df: pd.DataFrame | None = None,
    cleaned_csv_path: Path = CLEANED_OUTPUT_PATH,
) -> int:
    """
    Orchestrate the full warehouse loading process.

    Steps
    -----
    1. If no DataFrame is provided, read from *cleaned_csv_path*.
    2. Create (or reuse) the SQLAlchemy engine.
    3. Ensure the fact table exists.
    4. Bulk-load the DataFrame into ``fact_transactions``.
    5. Return the number of rows loaded.

    Parameters
    ----------
    df : pd.DataFrame | None, optional
        Cleaned DataFrame. When ``None``, falls back to reading the CSV at
        *cleaned_csv_path*.
    cleaned_csv_path : Path, optional
        Path to the cleaned CSV produced by the transformation layer
        (default: ``data/processed/cleaned.csv``).

    Returns
    -------
    int
        Number of rows successfully loaded into the warehouse.

    Raises
    ------
    FileNotFoundError
        If *cleaned_csv_path* is ``None`` and the CSV file does not exist.
    RuntimeError
        If the database connection or load operation fails.
    """
    logger.info("=== Warehouse load started ===")

    # Step 1 — resolve DataFrame
    if df is None:
        if not cleaned_csv_path.exists():
            raise FileNotFoundError(
                f"Cleaned CSV not found at '{cleaned_csv_path}'. "
                "Run the transformation layer first."
            )
        df = pd.read_csv(cleaned_csv_path)
        logger.info(
            "Read %d row(s) from '%s'.", len(df), cleaned_csv_path
        )

    # Step 2 — engine
    engine = get_engine()

    # Step 3 — ensure schema
    create_tables(engine)

    # Step 4 — load
    rows = load_to_fact(df, engine)

    logger.info("=== Warehouse load complete | %d row(s) loaded ===", rows)
    return rows


# ---------------------------------------------------------------------------
# Entry point (manual testing)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Build a minimal sample DataFrame and load it
    sample = pd.DataFrame(
        {
            "transaction_id": ["T001", "T002", "T003"],
            "date": ["2024-01-01", "2024-01-02", "2024-01-03"],
            "amount": [120.0, 8500.0, 45.0],
            "category": ["food", "electronics", "travel"],
            "is_large_txn": [False, True, False],
            "_source_file": ["sample.csv", "sample.csv", "sample.csv"],
        }
    )
    loaded = load(df=sample)
    print(f"Rows loaded: {loaded}")
