"""
transform.py
------------
Transformation layer for the Automated Data Pipeline System (ADPS).

Responsibilities:
  - Remove duplicate rows
  - Handle missing values (drop or fill based on column type)
  - Convert date-like columns to proper datetime format
  - Engineer the `is_large_txn` boolean feature (amount > 5000)
  - Save the cleaned DataFrame to data/processed/cleaned.csv
  - Return the cleaned DataFrame to the caller

No ingestion or data-quality-reporting logic lives here.
"""

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("adps.transformation")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DATA_DIR: Path = _PROJECT_ROOT / "data" / "processed"
CLEANED_OUTPUT_PATH: Path = PROCESSED_DATA_DIR / "cleaned.csv"

# Column name used to detect transaction amounts for feature engineering
AMOUNT_COLUMN: str = "amount"
LARGE_TXN_THRESHOLD: float = 5_000.0

# Heuristic: any column whose name contains these substrings is treated
# as a date column during auto-detection.
DATE_COLUMN_HINTS: tuple[str, ...] = ("date", "time", "timestamp", "dt")


# ---------------------------------------------------------------------------
# Step functions
# ---------------------------------------------------------------------------

def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """
    Drop exact duplicate rows from *df*.

    Parameters
    ----------
    df : pd.DataFrame
        Input DataFrame (not modified in place).

    Returns
    -------
    pd.DataFrame
        DataFrame with duplicate rows removed.
    """
    before = len(df)
    df = df.drop_duplicates()
    removed = before - len(df)
    if removed:
        logger.info("Removed %d duplicate row(s). Remaining: %d.", removed, len(df))
    else:
        logger.info("No duplicate rows found.")
    return df


def handle_missing_values(
    df: pd.DataFrame,
    numeric_fill: float = 0.0,
    categorical_fill: str = "Unknown",
    drop_threshold: float = 0.5,
) -> pd.DataFrame:
    """
    Handle missing values using a two-stage strategy:

    1. **Drop columns** whose missing-value ratio exceeds *drop_threshold*.
    2. **Fill remaining** missing values:
       - Numeric columns  → *numeric_fill*  (default ``0.0``)
       - Non-numeric cols → *categorical_fill* (default ``"Unknown"``)

    Parameters
    ----------
    df : pd.DataFrame
        Input DataFrame.
    numeric_fill : float, optional
        Fill value for numeric columns (default 0.0).
    categorical_fill : str, optional
        Fill value for non-numeric columns (default "Unknown").
    drop_threshold : float, optional
        Columns with a missing-value ratio above this are dropped (default 0.5).

    Returns
    -------
    pd.DataFrame
        DataFrame with missing values handled.
    """
    # Stage 1 — drop mostly-empty columns
    missing_ratio = df.isnull().mean()
    cols_to_drop = missing_ratio[missing_ratio > drop_threshold].index.tolist()
    if cols_to_drop:
        df = df.drop(columns=cols_to_drop)
        logger.info(
            "Dropped %d column(s) with >%.0f%% missing data: %s",
            len(cols_to_drop),
            drop_threshold * 100,
            cols_to_drop,
        )

    # Stage 2 — fill remaining nulls
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    categorical_cols = df.select_dtypes(exclude="number").columns.tolist()

    if numeric_cols:
        df[numeric_cols] = df[numeric_cols].fillna(numeric_fill)
        logger.info(
            "Filled missing numeric values with %s in: %s",
            numeric_fill,
            numeric_cols,
        )

    if categorical_cols:
        df[categorical_cols] = df[categorical_cols].fillna(categorical_fill)
        logger.info(
            "Filled missing categorical values with '%s' in: %s",
            categorical_fill,
            categorical_cols,
        )

    remaining_nulls = int(df.isnull().sum().sum())
    logger.info("Missing-value handling complete. Remaining nulls: %d.", remaining_nulls)
    return df


def convert_date_columns(
    df: pd.DataFrame,
    date_columns: Optional[list[str]] = None,
) -> pd.DataFrame:
    """
    Convert date-like columns to ``pd.Timestamp`` (``datetime64[ns]``).

    If *date_columns* is not provided, columns are auto-detected by checking
    whether their names contain any of the substrings in ``DATE_COLUMN_HINTS``.

    Parameters
    ----------
    df : pd.DataFrame
        Input DataFrame.
    date_columns : list[str] | None, optional
        Explicit list of column names to convert. If ``None``, auto-detected.

    Returns
    -------
    pd.DataFrame
        DataFrame with date columns cast to datetime.
    """
    if date_columns is None:
        date_columns = [
            col
            for col in df.columns
            if any(hint in col.lower() for hint in DATE_COLUMN_HINTS)
            and df[col].dtype == object  # only attempt on string-like columns
        ]

    if not date_columns:
        logger.info("No date columns detected for conversion.")
        return df

    for col in date_columns:
        try:
            df[col] = pd.to_datetime(df[col], infer_format=True, errors="coerce")
            nat_count = int(df[col].isna().sum())
            logger.info(
                "Converted '%s' to datetime. NaT introduced: %d.", col, nat_count
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not convert column '%s' to datetime: %s", col, exc)

    return df


def add_large_txn_flag(
    df: pd.DataFrame,
    amount_col: str = AMOUNT_COLUMN,
    threshold: float = LARGE_TXN_THRESHOLD,
) -> pd.DataFrame:
    """
    Add an ``is_large_txn`` boolean column flagging rows where the transaction
    amount exceeds *threshold* (default: 5 000).

    If *amount_col* is absent from *df*, the step is skipped with a warning.

    Parameters
    ----------
    df : pd.DataFrame
        Input DataFrame.
    amount_col : str, optional
        Name of the column that holds transaction amounts.
    threshold : float, optional
        Amount value above which a transaction is considered "large".

    Returns
    -------
    pd.DataFrame
        DataFrame with the new ``is_large_txn`` column appended (if applicable).
    """
    if amount_col not in df.columns:
        logger.warning(
            "Column '%s' not found — skipping 'is_large_txn' feature.", amount_col
        )
        return df

    df["is_large_txn"] = df[amount_col] > threshold
    large_count = int(df["is_large_txn"].sum())
    logger.info(
        "Feature 'is_large_txn' added (threshold=%.2f). Large transactions: %d / %d.",
        threshold,
        large_count,
        len(df),
    )
    return df


def save_cleaned_data(df: pd.DataFrame, output_path: Path = CLEANED_OUTPUT_PATH) -> None:
    """
    Persist the cleaned DataFrame to *output_path* as a CSV file.

    The parent directory is created automatically if it does not exist.

    Parameters
    ----------
    df : pd.DataFrame
        The cleaned DataFrame to save.
    output_path : Path, optional
        Destination CSV file path (default: ``data/processed/cleaned.csv``).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    logger.info(
        "Cleaned data saved to '%s' (%d rows, %d columns).",
        output_path,
        len(df),
        df.shape[1],
    )


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def transform(
    df: pd.DataFrame,
    date_columns: Optional[list[str]] = None,
    amount_col: str = AMOUNT_COLUMN,
    large_txn_threshold: float = LARGE_TXN_THRESHOLD,
    output_path: Path = CLEANED_OUTPUT_PATH,
) -> pd.DataFrame:
    """
    Orchestrate the full transformation pipeline.

    Steps
    -----
    1. Remove duplicates.
    2. Handle missing values.
    3. Convert date columns to datetime.
    4. Engineer ``is_large_txn`` feature.
    5. Save cleaned data to ``data/processed/cleaned.csv``.
    6. Return the cleaned DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        Raw DataFrame produced by the ingestion layer.
    date_columns : list[str] | None, optional
        Explicit column names to convert to datetime.
        Auto-detected when ``None``.
    amount_col : str, optional
        Column name for transaction amounts (default: ``"amount"``).
    large_txn_threshold : float, optional
        Threshold above which a transaction is flagged as large (default: 5 000).
    output_path : Path, optional
        Output path for the cleaned CSV.

    Returns
    -------
    pd.DataFrame
        Cleaned and feature-enriched DataFrame.
    """
    logger.info("=== Transformation started | Input shape: %s ===", df.shape)

    df = remove_duplicates(df)
    df = handle_missing_values(df)
    df = convert_date_columns(df, date_columns=date_columns)
    df = add_large_txn_flag(df, amount_col=amount_col, threshold=large_txn_threshold)
    save_cleaned_data(df, output_path=output_path)

    logger.info("=== Transformation complete | Output shape: %s ===", df.shape)
    return df


# ---------------------------------------------------------------------------
# Entry point (manual testing)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Quick smoke-test using a tiny inline DataFrame
    sample = pd.DataFrame(
        {
            "transaction_id": [1, 2, 2, 3],
            "date": ["2024-01-01", "2024-01-02", "2024-01-02", None],
            "amount": [100.0, 7500.0, 7500.0, None],
            "category": ["food", None, None, "travel"],
        }
    )
    cleaned = transform(sample)
    print(cleaned.to_string(index=False))
