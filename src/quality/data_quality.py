"""
data_quality.py
---------------
Data-quality layer for the Automated Data Pipeline System (ADPS).

Responsibilities:
  - Check for missing values
  - Check for duplicate rows
  - Detect invalid (NaT) datetime entries in date columns
  - Detect negative values in an amount column
  - Consolidate all findings into a single quality report dictionary
  - Save the report to data/logs/data_quality.json

No transformations are performed here — this module is read-only.
"""

import json
import logging
from datetime import datetime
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
logger = logging.getLogger("adps.quality")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR: Path = _PROJECT_ROOT / "data" / "logs"
QUALITY_REPORT_PATH: Path = LOGS_DIR / "data_quality.json"

AMOUNT_COLUMN: str = "amount"
DATE_COLUMN_HINTS: tuple[str, ...] = ("date", "time", "timestamp", "dt")


# ---------------------------------------------------------------------------
# Individual check functions
# ---------------------------------------------------------------------------

def check_missing_values(df: pd.DataFrame) -> dict:
    """
    Count missing (NaN / None) cells per column and in total.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to inspect.

    Returns
    -------
    dict
        Keys:
        - ``total_missing``  : int   — overall null cell count
        - ``missing_per_col``: dict  — {column_name: null_count} (non-zero only)
        - ``status``         : str   — ``"PASS"`` or ``"FAIL"``
    """
    try:
        per_col = df.isnull().sum()
        non_zero = per_col[per_col > 0].to_dict()
        total = int(per_col.sum())

        status = "PASS" if total == 0 else "FAIL"
        logger.info(
            "[check_missing_values] Total missing cells: %d — %s", total, status
        )
        return {
            "total_missing": total,
            "missing_per_col": {k: int(v) for k, v in non_zero.items()},
            "status": status,
        }
    except Exception as exc:
        logger.error("[check_missing_values] Error: %s", exc)
        return {"total_missing": -1, "missing_per_col": {}, "status": "ERROR", "error": str(exc)}


def check_duplicates(df: pd.DataFrame) -> dict:
    """
    Count fully duplicate rows in the DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to inspect.

    Returns
    -------
    dict
        Keys:
        - ``duplicate_row_count``: int — number of duplicate rows
        - ``status``             : str — ``"PASS"`` or ``"FAIL"``
    """
    try:
        count = int(df.duplicated().sum())
        status = "PASS" if count == 0 else "FAIL"
        logger.info(
            "[check_duplicates] Duplicate rows found: %d — %s", count, status
        )
        return {"duplicate_row_count": count, "status": status}
    except Exception as exc:
        logger.error("[check_duplicates] Error: %s", exc)
        return {"duplicate_row_count": -1, "status": "ERROR", "error": str(exc)}


def check_invalid_dates(
    df: pd.DataFrame,
    date_columns: Optional[list[str]] = None,
) -> dict:
    """
    Detect rows containing NaT (not-a-time) values in datetime columns.

    If *date_columns* is not provided, columns are auto-detected by checking
    whether their name contains any substring in ``DATE_COLUMN_HINTS`` and
    they already hold a datetime dtype.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to inspect.
    date_columns : list[str] | None, optional
        Explicit list of datetime column names to check.
        When ``None``, datetime columns are auto-detected.

    Returns
    -------
    dict
        Keys:
        - ``checked_columns``      : list[str] — columns that were inspected
        - ``invalid_dates_per_col``: dict      — {column: NaT count} (non-zero only)
        - ``total_invalid_dates``  : int       — total NaT cells across all checked cols
        - ``status``               : str       — ``"PASS"``, ``"FAIL"``, or ``"SKIPPED"``
    """
    try:
        if date_columns is None:
            date_columns = [
                col for col in df.columns
                if pd.api.types.is_datetime64_any_dtype(df[col])
                or any(hint in col.lower() for hint in DATE_COLUMN_HINTS)
            ]

        if not date_columns:
            logger.info("[check_invalid_dates] No date columns found — skipped.")
            return {
                "checked_columns": [],
                "invalid_dates_per_col": {},
                "total_invalid_dates": 0,
                "status": "SKIPPED",
            }

        invalid_per_col: dict[str, int] = {}
        for col in date_columns:
            if col not in df.columns:
                logger.warning("[check_invalid_dates] Column '%s' not in DataFrame — skipping.", col)
                continue
            # Coerce to datetime if not already, then count NaT
            parsed = pd.to_datetime(df[col], errors="coerce")
            nat_count = int(parsed.isna().sum())
            if nat_count:
                invalid_per_col[col] = nat_count

        total = sum(invalid_per_col.values())
        status = "PASS" if total == 0 else "FAIL"
        logger.info(
            "[check_invalid_dates] Checked %d column(s). Invalid date rows: %d — %s",
            len(date_columns),
            total,
            status,
        )
        return {
            "checked_columns": date_columns,
            "invalid_dates_per_col": invalid_per_col,
            "total_invalid_dates": total,
            "status": status,
        }
    except Exception as exc:
        logger.error("[check_invalid_dates] Error: %s", exc)
        return {
            "checked_columns": [],
            "invalid_dates_per_col": {},
            "total_invalid_dates": -1,
            "status": "ERROR",
            "error": str(exc),
        }


def check_negative_amounts(
    df: pd.DataFrame,
    amount_col: str = AMOUNT_COLUMN,
) -> dict:
    """
    Detect rows where the transaction amount is negative.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to inspect.
    amount_col : str, optional
        Name of the column that holds transaction amounts (default: ``"amount"``).

    Returns
    -------
    dict
        Keys:
        - ``amount_column``        : str  — column that was checked
        - ``negative_amount_count``: int  — rows with amount < 0
        - ``status``               : str  — ``"PASS"``, ``"FAIL"``, or ``"SKIPPED"``
    """
    try:
        if amount_col not in df.columns:
            logger.warning(
                "[check_negative_amounts] Column '%s' not found — skipped.", amount_col
            )
            return {
                "amount_column": amount_col,
                "negative_amount_count": 0,
                "status": "SKIPPED",
            }

        count = int((df[amount_col] < 0).sum())
        status = "PASS" if count == 0 else "FAIL"
        logger.info(
            "[check_negative_amounts] Negative values in '%s': %d — %s",
            amount_col,
            count,
            status,
        )
        return {
            "amount_column": amount_col,
            "negative_amount_count": count,
            "status": status,
        }
    except Exception as exc:
        logger.error("[check_negative_amounts] Error: %s", exc)
        return {
            "amount_column": amount_col,
            "negative_amount_count": -1,
            "status": "ERROR",
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# Report generation & persistence
# ---------------------------------------------------------------------------

def save_quality_report(report: dict, output_path: Path = QUALITY_REPORT_PATH) -> None:
    """
    Serialize *report* to a JSON file at *output_path*.

    The parent directory is created automatically if it does not exist.

    Parameters
    ----------
    report : dict
        Quality report dictionary to persist.
    output_path : Path, optional
        Destination file path (default: ``data/logs/data_quality.json``).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=4, default=str)
    logger.info("Quality report saved to '%s'.", output_path)


def generate_quality_report(
    df: pd.DataFrame,
    date_columns: Optional[list[str]] = None,
    amount_col: str = AMOUNT_COLUMN,
    output_path: Path = QUALITY_REPORT_PATH,
) -> dict:
    """
    Run all quality checks and consolidate results into a single report.

    Checks performed
    ----------------
    1. Missing values
    2. Duplicate rows
    3. Invalid dates (NaT)
    4. Negative amounts

    The report is saved to ``data/logs/data_quality.json`` and returned as a
    Python dictionary.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to evaluate (read-only — not modified).
    date_columns : list[str] | None, optional
        Explicit date column names for the invalid-date check.
        Auto-detected when ``None``.
    amount_col : str, optional
        Column name used for the negative-amount check (default: ``"amount"``).
    output_path : Path, optional
        Where to save the JSON report.

    Returns
    -------
    dict
        Consolidated quality report with the following top-level keys:

        - ``generated_at``    : ISO 8601 timestamp
        - ``dataset_shape``   : {rows, columns}
        - ``missing_values``  : result of :func:`check_missing_values`
        - ``duplicates``      : result of :func:`check_duplicates`
        - ``invalid_dates``   : result of :func:`check_invalid_dates`
        - ``negative_amounts``: result of :func:`check_negative_amounts`
        - ``overall_status``  : ``"PASS"`` if all checks pass, else ``"FAIL"``
    """
    logger.info("=== Data quality report generation started | Shape: %s ===", df.shape)

    missing   = check_missing_values(df)
    dupes     = check_duplicates(df)
    inv_dates = check_invalid_dates(df, date_columns=date_columns)
    neg_amts  = check_negative_amounts(df, amount_col=amount_col)

    check_statuses = [
        missing["status"],
        dupes["status"],
        inv_dates["status"],
        neg_amts["status"],
    ]
    overall = "PASS" if all(s in ("PASS", "SKIPPED") for s in check_statuses) else "FAIL"

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "dataset_shape": {"rows": len(df), "columns": df.shape[1]},
        "missing_values": missing,
        "duplicates": dupes,
        "invalid_dates": inv_dates,
        "negative_amounts": neg_amts,
        "overall_status": overall,
    }

    save_quality_report(report, output_path=output_path)
    logger.info("=== Data quality report complete | Overall: %s ===", overall)
    return report


# ---------------------------------------------------------------------------
# Entry point (manual testing)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sample = pd.DataFrame(
        {
            "transaction_id": [1, 2, 2, 3, 4],
            "date": ["2024-01-01", "2024-01-02", "2024-01-02", "not-a-date", None],
            "amount": [100.0, 7500.0, 7500.0, -50.0, None],
            "category": ["food", None, None, "travel", "retail"],
        }
    )
    # Convert date column so the invalid-date check exercises the NaT path
    sample["date"] = pd.to_datetime(sample["date"], errors="coerce")

    report = generate_quality_report(sample)
    print(json.dumps(report, indent=4, default=str))
