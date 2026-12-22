"""
Phase 1, stage 3: parse the current (and, once fetched, historical) FDA
Paragraph IV list files into data/final/piv_list.csv (latest snapshot) and
data/final/piv_history.csv (every snapshot, for status-change tracking).

The current snapshot is parsed from FDA's Excel export (the reliable,
native-table source). FDA only started offering Excel in the last month or
two, so every historical snapshot predates it and is PDF-only — those are
parsed with pdfplumber's table extraction, validated against the Excel parse
of the current file (same row count, identical sample rows; see
04_audit_piv_list.py) before being trusted for the historical series.

Usage:
    python src/03_parse_piv_list.py
"""
from __future__ import annotations

import csv
import sys
from dataclasses import asdict
from pathlib import Path

import openpyxl

from common import DATA_FINAL, DATA_INTERIM, DATA_RAW, setup_logging
from piv_parsing import (
    check_header,
    extract_pdf_table_rows,
    extract_snapshot_date,
    is_blank_row,
    parse_row,
)

STAGE = "03_parse_piv_list"

FIELDNAMES = [
    "snapshot_date", "row_id", "row_id_fallback", "drug_name", "drug_match_key",
    "dosage_form", "strength", "rld_name", "nda_number", "rld_nda_raw",
    "date_of_submission", "date_of_submission_raw", "pre_mma",
    "num_andas_submitted", "status_tags", "status_raw", "status_anomaly",
    "status_decision_pairs",
    "decision_posting_date", "decision_posting_date_raw",
    "first_applicant_approval_date", "first_applicant_approval_date_raw",
    "first_commercial_marketing_date", "first_commercial_marketing_date_raw",
    "last_qualifying_patent_expiration", "last_qualifying_patent_expiration_raw",
    "date_fields_multivalue",
    "extraction_method", "source_file",
]


def parse_excel_snapshot(xlsx_path: Path, logger) -> tuple[str, list[dict]]:
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    sheet_name = wb.sheetnames[0]
    ws = wb[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)

    title_row = next(rows_iter)
    snapshot_date = extract_snapshot_date(title_row[0])
    if not snapshot_date:
        logger.warning("Could not extract snapshot date from title row %r; using None", title_row)

    header_row = next(rows_iter)
    check_header(header_row, logger)

    parsed_rows = []
    blank_skipped = 0
    for i, row in enumerate(rows_iter, start=3):
        if is_blank_row(row):
            blank_skipped += 1
            continue
        parsed = parse_row(row, i, logger)
        record = asdict(parsed)
        record["snapshot_date"] = snapshot_date
        record["extraction_method"] = "excel"
        record["source_file"] = str(xlsx_path)
        parsed_rows.append(record)

    wb.close()
    logger.info(
        "Parsed %s: %d data rows, %d fully-blank rows skipped, snapshot_date=%s",
        xlsx_path.name, len(parsed_rows), blank_skipped, snapshot_date,
    )
    return snapshot_date, parsed_rows


def parse_pdf_snapshot(pdf_path: Path, logger) -> tuple[str, list[dict]]:
    snapshot_date, raw_rows = extract_pdf_table_rows(pdf_path, logger)

    parsed_rows = []
    for i, row in enumerate(raw_rows, start=1):
        parsed = parse_row(row, i, logger)
        record = asdict(parsed)
        record["snapshot_date"] = snapshot_date
        record["extraction_method"] = "pdf"
        record["source_file"] = str(pdf_path)
        parsed_rows.append(record)

    logger.info(
        "Parsed %s (PDF): %d data rows, snapshot_date=%s",
        pdf_path.name, len(parsed_rows), snapshot_date,
    )
    return snapshot_date, parsed_rows


def write_csv(path: Path, rows: list[dict], logger) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in FIELDNAMES})
    tmp_path.replace(path)
    logger.info("Wrote %d rows to %s", len(rows), path)


def main() -> int:
    logger = setup_logging(STAGE)
    logger.info("Starting %s", STAGE)

    all_snapshot_rows: dict[str, list[dict]] = {}

    current_xlsx = DATA_RAW / "current" / "piv_list_current.xlsx"
    if not current_xlsx.exists():
        logger.error("Current Excel source not found at %s — run 01_fetch_piv_sources.py first", current_xlsx)
        return 1

    snapshot_date, rows = parse_excel_snapshot(current_xlsx, logger)
    key = snapshot_date or "current_unknown_date"
    all_snapshot_rows[key] = rows

    historical_dir = DATA_RAW / "historical"
    historical_excels = sorted(historical_dir.glob("*/piv_list_*.xlsx")) if historical_dir.exists() else []
    historical_pdfs_only = []
    for snap_dir in sorted(historical_dir.glob("*")) if historical_dir.exists() else []:
        has_excel = any(snap_dir.glob("*.xlsx"))
        has_pdf = any(snap_dir.glob("*.pdf"))
        if has_pdf and not has_excel:
            historical_pdfs_only.append(next(snap_dir.glob("*.pdf")))

    for xlsx_path in historical_excels:
        snap_date, rows = parse_excel_snapshot(xlsx_path, logger)
        key = snap_date or xlsx_path.parent.name
        all_snapshot_rows[key] = rows

    for pdf_path in historical_pdfs_only:
        snap_date, rows = parse_pdf_snapshot(pdf_path, logger)
        key = snap_date or pdf_path.parent.name
        if key in all_snapshot_rows:
            logger.warning(
                "Snapshot date %s already has rows from another file; keeping the earlier one "
                "and skipping %s", key, pdf_path,
            )
            continue
        all_snapshot_rows[key] = rows

    if not all_snapshot_rows:
        logger.error("No snapshots parsed — nothing to write")
        return 1

    latest_key = max(k for k in all_snapshot_rows if k != "current_unknown_date") \
        if any(k != "current_unknown_date" for k in all_snapshot_rows) \
        else "current_unknown_date"
    latest_rows = all_snapshot_rows[latest_key]
    write_csv(DATA_FINAL / "piv_list.csv", latest_rows, logger)

    history_rows = [row for rows in all_snapshot_rows.values() for row in rows]
    write_csv(DATA_FINAL / "piv_history.csv", history_rows, logger)

    DATA_INTERIM.mkdir(parents=True, exist_ok=True)
    logger.info(
        "%s complete: %d snapshot(s) parsed, latest=%s (%d rows), history total=%d rows",
        STAGE, len(all_snapshot_rows), latest_key, len(latest_rows), len(history_rows),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
