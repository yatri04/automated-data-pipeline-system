"""
main.py
-------
Entry point for the Automated Data Pipeline System (ADPS).

Pipeline order
--------------
1. Ingest    — read CSV files from data/raw/  →  df_raw
2. Transform — clean & feature-engineer       →  df_clean
3. Quality   — run data-quality checks        →  quality_report
4. Load      — write to SQLite warehouse      →  rows_loaded

This script is designed to be:
  - Run locally:    python main.py
  - Triggered by n8n via a shell/exec node
"""

import logging
import sys
from datetime import datetime

# ---------------------------------------------------------------------------
# Logging — configure before any module import so sub-loggers inherit setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),          # console output (n8n captures this)
    ],
)
logger = logging.getLogger("adps.pipeline")

# ---------------------------------------------------------------------------
# Internal module imports
# ---------------------------------------------------------------------------
from src.ingestion.ingest import ingest                          # noqa: E402
from src.transformation.transform import transform               # noqa: E402
from src.quality.data_quality import generate_quality_report     # noqa: E402
from src.warehouse.load import load                              # noqa: E402


# ---------------------------------------------------------------------------
# Pipeline orchestrator
# ---------------------------------------------------------------------------

def run_pipeline() -> None:
    """
    Execute the full ADPS ETL pipeline and print a summary report.

    Steps
    -----
    1. Ingest raw CSVs from data/raw/.
    2. Transform (deduplicate, fill nulls, parse dates, flag large transactions).
    3. Run data-quality checks and save report to data/logs/data_quality.json.
    4. Load cleaned data into the SQLite warehouse (fact_transactions table).

    Exits with code 1 on any unrecoverable error so n8n can detect failure.
    """
    started_at = datetime.now()
    logger.info("=" * 60)
    logger.info("ADPS Pipeline started at %s", started_at.strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("=" * 60)

    # ------------------------------------------------------------------ #
    # Step 1 — Ingestion                                                   #
    # ------------------------------------------------------------------ #
    try:
        logger.info("--- Step 1/4: Ingestion ---")
        df_raw = ingest()
        raw_rows = len(df_raw)
        logger.info("Ingestion complete. Raw rows: %d", raw_rows)
    except Exception as exc:
        logger.error("Ingestion failed: %s", exc, exc_info=True)
        sys.exit(1)

    # ------------------------------------------------------------------ #
    # Step 2 — Transformation                                              #
    # ------------------------------------------------------------------ #
    try:
        logger.info("--- Step 2/4: Transformation ---")
        df_clean = transform(df_raw)
        clean_rows = len(df_clean)
        logger.info("Transformation complete. Cleaned rows: %d", clean_rows)
    except Exception as exc:
        logger.error("Transformation failed: %s", exc, exc_info=True)
        sys.exit(1)

    # ------------------------------------------------------------------ #
    # Step 3 — Data Quality                                                #
    # ------------------------------------------------------------------ #
    try:
        logger.info("--- Step 3/4: Data Quality ---")
        quality_report = generate_quality_report(df_clean)
        quality_status = quality_report.get("overall_status", "UNKNOWN")
        logger.info("Quality check complete. Overall status: %s", quality_status)
    except Exception as exc:
        logger.error("Data quality check failed: %s", exc, exc_info=True)
        sys.exit(1)

    # ------------------------------------------------------------------ #
    # Step 4 — Load to Warehouse                                           #
    # ------------------------------------------------------------------ #
    try:
        logger.info("--- Step 4/4: Warehouse Load ---")
        rows_loaded = load(df_clean)
        logger.info("Load complete. Rows written to DB: %d", rows_loaded)
    except Exception as exc:
        logger.error("Warehouse load failed: %s", exc, exc_info=True)
        sys.exit(1)

    # ------------------------------------------------------------------ #
    # Pipeline Summary                                                      #
    # ------------------------------------------------------------------ #
    elapsed = datetime.now() - started_at
    separator = "=" * 60

    summary = f"""
{separator}
  ADPS Pipeline Summary
{separator}
  Status          : SUCCESS
  Started at      : {started_at.strftime("%Y-%m-%d %H:%M:%S")}
  Elapsed         : {str(elapsed).split('.')[0]}

  Raw rows        : {raw_rows}
  Cleaned rows    : {clean_rows}
  Rows dropped    : {raw_rows - clean_rows}
  Rows loaded (DB): {rows_loaded}

  Quality status  : {quality_status}
{separator}
"""
    print(summary)
    logger.info("Pipeline finished successfully in %s.", str(elapsed).split(".")[0])


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    run_pipeline()
