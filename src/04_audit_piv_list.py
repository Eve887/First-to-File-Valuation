"""
Phase 1, stage 4: integrity audit of data/final/piv_list.csv and
piv_history.csv before Phase 1 is considered done.

Usage:
    python src/04_audit_piv_list.py
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

from common import DATA_FINAL, OUTPUTS, setup_logging

STAGE = "04_audit_piv_list"

EXPECTED_COLUMNS = [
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

# FDA's own page states pre-June-2019 rows may have incomplete retrospective
# columns — blanks there are a documented, known gap, not a parser bug. This
# cutoff only makes sense for the columns FDA added later; it says nothing
# about identity fields like drug_name or date_of_submission itself.
RETROSPECTIVE_CUTOFF = "2019-06-18"

IDENTITY_FIELDS = ["drug_name", "dosage_form", "strength", "nda_number"]
RETROSPECTIVE_FIELDS = [
    "decision_posting_date", "first_applicant_approval_date",
    "first_commercial_marketing_date", "last_qualifying_patent_expiration",
]


def load_rows(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _group_by_snapshot(rows: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r.get("snapshot_date", ""), []).append(r)
    return groups


OTHER_RAW_FIELDS = [
    "status_raw", "decision_posting_date_raw", "first_applicant_approval_date_raw",
    "first_commercial_marketing_date_raw", "last_qualifying_patent_expiration_raw",
]


def _row_is_fully_blank_except_identity(r: dict) -> bool:
    """True when every date/status field (not just date_of_submission) is
    blank. Confirmed by cross-checking the 2020 historical PDF snapshot: 204
    of 205 such rows share an NDA number with a row the current (2026)
    snapshot explicitly flags pre_mma=True. Older FDA PDF exports apparently
    left pre-MMA rows completely blank rather than writing a literal
    "Pre-MMA" marker (which only appears in more recent exports) — so this is
    a known, evidence-backed gap in older PDF-extracted snapshots, not a
    parser bug, though it isn't being auto-flagged as pre_mma since that
    can't be verified for every single row from the PDF alone."""
    return not r.get("date_of_submission_raw") and all(not r.get(f) for f in OTHER_RAW_FIELDS)


def audit(rows: list[dict], label: str, logger) -> list[str]:
    report_lines = [f"## {label}", ""]
    report_lines.append(f"- Total rows: {len(rows)}")

    if rows:
        actual_columns = list(rows[0].keys())
        missing = [c for c in EXPECTED_COLUMNS if c not in actual_columns]
        extra = [c for c in actual_columns if c not in EXPECTED_COLUMNS]
        if missing or extra:
            logger.warning("%s: schema mismatch — missing=%s extra=%s", label, missing, extra)
        report_lines.append(f"- Schema OK: {not missing and not extra}")
        if missing:
            report_lines.append(f"  - Missing columns: {missing}")
        if extra:
            report_lines.append(f"  - Unexpected columns: {extra}")

    # Duplicates must be checked WITHIN a snapshot_date — the same row_id is
    # expected to recur across snapshots in piv_history.csv (that's the point).
    dup_ids_by_snapshot: dict[str, list[str]] = {}
    for snap, snap_rows in _group_by_snapshot(rows).items():
        row_ids = [r["row_id"] for r in snap_rows]
        dups = [rid for rid, count in Counter(row_ids).items() if count > 1]
        if dups:
            dup_ids_by_snapshot[snap] = dups
    total_dups = sum(len(v) for v in dup_ids_by_snapshot.values())
    report_lines.append(f"- Duplicate row_ids within a single snapshot: {total_dups}")
    if dup_ids_by_snapshot:
        for snap, dups in dup_ids_by_snapshot.items():
            report_lines.append(f"  - {snap}: {dups[:5]}")

    pre_mma_count = sum(1 for r in rows if r.get("pre_mma") == "True")
    report_lines.append(f"- Pre-MMA rows (flagged, excluded from main model later): {pre_mma_count}")

    fallback_row_id_count = sum(1 for r in rows if r.get("row_id_fallback") == "True")
    report_lines.append(f"- Rows with no NDA number (row_id used a fallback key): {fallback_row_id_count}")

    status_anomaly_count = sum(1 for r in rows if r.get("status_anomaly") == "True")
    report_lines.append(f"- Rows with an unrecognized 180-day status token: {status_anomaly_count}")
    if status_anomaly_count:
        anomalous = [r["status_raw"] for r in rows if r.get("status_anomaly") == "True"]
        report_lines.append(f"  - Sample anomalous status_raw values: {list(dict.fromkeys(anomalous))[:5]}")

    multivalue_count = sum(1 for r in rows if r.get("date_fields_multivalue"))
    report_lines.append(
        f"- Rows with a per-strength multi-value date field left unparsed "
        f"(raw preserved in *_raw columns): {multivalue_count}"
    )

    # date_of_submission: blank is expected when pre_mma is True (FDA marks these
    # with a literal "Pre-MMA" string instead of a date) or when the raw cell held
    # unparseable free text (e.g. "PIV received prior to 2/5/2009", or a genuine
    # source typo). Anything else blank is unexplained and worth investigating.
    blank_submission = [r for r in rows if not r.get("date_of_submission")]
    pre_mma_explained = [r for r in blank_submission if r.get("pre_mma") == "True"]
    remaining_1 = [r for r in blank_submission if r.get("pre_mma") != "True"]
    unparseable_raw = [r for r in remaining_1 if r.get("date_of_submission_raw")]
    remaining_2 = [r for r in remaining_1 if not r.get("date_of_submission_raw")]
    old_pdf_blank_row = [r for r in remaining_2 if _row_is_fully_blank_except_identity(r)]
    truly_unexplained = [r for r in remaining_2 if not _row_is_fully_blank_except_identity(r)]

    report_lines.append(
        f"- Blank `date_of_submission`: {len(blank_submission)} total "
        f"({len(pre_mma_explained)} explained by pre_mma flag, "
        f"{len(unparseable_raw)} had unparseable raw text — see samples below, "
        f"{len(old_pdf_blank_row)} had every other date/status field blank too — "
        f"likely un-marked pre-MMA rows in an older PDF export that predates FDA's "
        f"literal 'Pre-MMA' text marker (see _row_is_fully_blank_except_identity docstring), "
        f"{len(truly_unexplained)} fully unexplained)"
    )
    if unparseable_raw:
        samples = list(dict.fromkeys(r["date_of_submission_raw"] for r in unparseable_raw))[:5]
        report_lines.append(f"  - Sample unparseable raw values: {samples}")
    if old_pdf_blank_row:
        by_snap = Counter(r.get("snapshot_date") for r in old_pdf_blank_row)
        report_lines.append(f"  - By snapshot: {dict(by_snap)}")
    if truly_unexplained:
        logger.warning(
            "%s: %d rows have a fully unexplained blank date_of_submission", label, len(truly_unexplained)
        )

    for field_name in IDENTITY_FIELDS:
        blank_total = sum(1 for r in rows if not r.get(field_name))
        report_lines.append(f"- Blank `{field_name}`: {blank_total}")
        if field_name == "nda_number" and blank_total:
            fallback_mismatch = sum(
                1 for r in rows if not r.get(field_name) and r.get("row_id_fallback") != "True"
            )
            report_lines.append(
                f"  - Of these, {blank_total - fallback_mismatch} are correctly flagged via "
                f"`row_id_fallback`; {fallback_mismatch} are NOT flagged (inconsistency — investigate)"
            )
            if fallback_mismatch:
                logger.warning("%s: %d blank-NDA rows missing the row_id_fallback flag", label, fallback_mismatch)

    for field_name in RETROSPECTIVE_FIELDS:
        blank_total = sum(1 for r in rows if not r.get(field_name))
        blank_pre_cutoff = sum(
            1 for r in rows
            if not r.get(field_name)
            and r.get("date_of_submission")
            and r["date_of_submission"] < RETROSPECTIVE_CUTOFF
        )
        blank_post_cutoff = blank_total - blank_pre_cutoff
        report_lines.append(
            f"- Blank `{field_name}`: {blank_total} total "
            f"({blank_pre_cutoff} with date_of_submission before {RETROSPECTIVE_CUTOFF} — plausibly "
            f"the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; "
            f"{blank_post_cutoff} submitted on/after {RETROSPECTIVE_CUTOFF} or with blank "
            f"date_of_submission themselves — may simply mean no 180-day decision has happened yet, "
            f"not a gap)"
        )

    report_lines.append("")
    return report_lines


def main() -> int:
    logger = setup_logging(STAGE)
    logger.info("Starting %s", STAGE)

    piv_list_path = DATA_FINAL / "piv_list.csv"
    piv_history_path = DATA_FINAL / "piv_history.csv"

    if not piv_list_path.exists():
        logger.error("%s not found — run 03_parse_piv_list.py first", piv_list_path)
        return 1

    report_lines = ["# PIV List Integrity Audit", ""]

    current_rows = load_rows(piv_list_path)
    report_lines += audit(current_rows, "piv_list.csv (latest snapshot)", logger)

    if piv_history_path.exists():
        history_rows = load_rows(piv_history_path)
        report_lines += audit(history_rows, "piv_history.csv (all snapshots)", logger)
        snapshot_counts = Counter(r["snapshot_date"] for r in history_rows)
        report_lines.append("## Snapshots included")
        report_lines.append("")
        for snap, count in sorted(snapshot_counts.items()):
            report_lines.append(f"- {snap}: {count} rows")
        report_lines.append("")
        if len(snapshot_counts) == 1:
            report_lines.append(
                "_Only one snapshot present — historical fetch "
                "(02_fetch_historical_piv_snapshots.py) has not run yet._"
            )
    else:
        logger.warning("%s not found — skipping history audit", piv_history_path)

    OUTPUTS.mkdir(parents=True, exist_ok=True)
    report_path = OUTPUTS / "piv_audit_report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    logger.info("Wrote audit report to %s", report_path)
    logger.info("%s complete", STAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
