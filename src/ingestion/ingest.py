"""
ingest.py
---------
Ingestion layer for the Automated Data Pipeline System (ADPS).

Responsibilities:
  - Discover CSV files in data/raw/
  - Validate file existence and readability
  - Load each CSV into a Pandas DataFrame
  - Concatenate all DataFrames into a single raw dataset
  - Save the combined dataset to data/raw/ingested.csv
  - Return the combined DataFrame to the caller

No transformation or data-quality logic is performed here.
"""

import logging
import os
from pathlib import Path
from typing import Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("adps.ingestion")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
# Resolve paths relative to the project root (two levels above src/ingestion/)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR: Path = _PROJECT_ROOT / "data" / "raw"
INGESTED_OUTPUT_PATH: Path = RAW_DATA_DIR / "ingested.csv"


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------

def get_csv_files(directory: Path) -> list[Path]:
    """
    Return a sorted list of all .csv files found in *directory*.

    Parameters
    ----------
    directory : Path
        The folder to scan for CSV files.

    Returns
    -------
    list[Path]
        Sorted list of CSV file paths (excludes 'ingested.csv' to avoid
        re-ingesting already-combined output).

    Raises
    ------
    FileNotFoundError
        If *directory* does not exist.
    """
    if not directory.exists():
        raise FileNotFoundError(
            f"Raw data directory not found: {directory}"
        )

    csv_files = sorted(
        f for f in directory.glob("*.csv")
        if f.name != INGESTED_OUTPUT_PATH.name  # skip own output file
    )

    logger.info("Scanned '%s' — found %d CSV file(s).", directory, len(csv_files))
    return csv_files


def validate_file(filepath: Path) -> bool:
    """
    Validate that *filepath* exists and is a non-empty, readable file.

    Parameters
    ----------
    filepath : Path
        Path to the file to validate.

    Returns
    -------
    bool
        True if the file is valid, False otherwise.
    """
    if not filepath.exists():
        logger.warning("File not found — skipping: %s", filepath)
        return False

    if not filepath.is_file():
        logger.warning("Path is not a file — skipping: %s", filepath)
        return False

    if filepath.stat().st_size == 0:
        logger.warning("File is empty — skipping: %s", filepath)
        return False

    logger.debug("Validation passed: %s", filepath.name)
    return True


def load_csv(filepath: Path) -> Optional[pd.DataFrame]:
    """
    Load a single CSV file into a Pandas DataFrame.

    Adds a ``_source_file`` column so rows can be traced back to their origin.

    Parameters
    ----------
    filepath : Path
        Path to the CSV file.

    Returns
    -------
    pd.DataFrame | None
        Loaded DataFrame, or None if an error occurs during loading.
    """
    try:
        df = pd.read_csv(filepath)
        df["_source_file"] = filepath.name
        logger.info(
            "Loaded '%s' — %d row(s), %d column(s).",
            filepath.name,
            len(df),
            df.shape[1],
        )
        return df
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to load '%s': %s", filepath.name, exc)
        return None


def save_ingested_data(df: pd.DataFrame, output_path: Path) -> None:
    """
    Persist the combined DataFrame to *output_path* as a CSV file.

    The parent directory is created automatically if it does not exist.

    Parameters
    ----------
    df : pd.DataFrame
        The DataFrame to save.
    output_path : Path
        Destination file path.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    logger.info(
        "Ingested data saved to '%s' (%d rows).",
        output_path,
        len(df),
    )


def ingest(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """
    Orchestrate the full ingestion process.

    Steps
    -----
    1. Discover CSV files inside *raw_dir*.
    2. Validate each file.
    3. Load valid files into individual DataFrames.
    4. Concatenate all DataFrames.
    5. Save the combined dataset to ``data/raw/ingested.csv``.
    6. Return the combined DataFrame.

    Parameters
    ----------
    raw_dir : Path, optional
        Directory to scan for CSV files.
        Defaults to ``data/raw/`` relative to the project root.

    Returns
    -------
    pd.DataFrame
        Combined DataFrame containing all ingested records.

    Raises
    ------
    RuntimeError
        If no valid CSV files are found or all files fail to load.
    """
    logger.info("=== Ingestion started ===")

    # Step 1 — Discover
    csv_files = get_csv_files(raw_dir)
    if not csv_files:
        raise RuntimeError(f"No CSV files found in '{raw_dir}'.")

    # Steps 2 & 3 — Validate + Load
    dataframes: list[pd.DataFrame] = []
    for filepath in csv_files:
        if validate_file(filepath):
            df = load_csv(filepath)
            if df is not None:
                dataframes.append(df)

    if not dataframes:
        raise RuntimeError(
            "Ingestion failed: all discovered CSV files were invalid or unreadable."
        )

    # Step 4 — Concatenate
    combined_df = pd.concat(dataframes, ignore_index=True)
    logger.info(
        "Combined dataset: %d row(s) across %d file(s).",
        len(combined_df),
        len(dataframes),
    )

    # Step 5 — Save
    save_ingested_data(combined_df, INGESTED_OUTPUT_PATH)

    logger.info("=== Ingestion complete ===")

    # Step 6 — Return
    return combined_df


# ---------------------------------------------------------------------------
# Entry point (for quick manual testing)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    result_df = ingest()
    print(result_df.head())
