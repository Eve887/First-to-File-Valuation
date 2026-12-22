"""
Phase 2, stage 2: fetch each case's first docket entry (almost always the
complaint) from CourtListener, preserving the free RECAP-provided plain text
when available. This is the source Phase 3 will mine for the actual drug
name, ANDA number(s), and patent numbers at issue (the docket metadata from
05_fetch_courtlistener_cases.py only has the suing/sued COMPANY names, not
the drug).

A small sample (8 of 152 Sun Pharma cases) showed ~87% already have free
plain_text via RECAP — no PACER purchase needed for most cases. Cases
without free text are recorded as such (never silently skipped) rather than
purchased automatically; PACER retrieval is a separate, explicit, costed
step this script does not perform.

Usage:
    python src/06_fetch_complaint_text.py --company "Sun Pharma" [--dry-run] [--force]
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

from common import (
    DATA_FINAL,
    DATA_INTERIM,
    DATA_RAW,
    atomic_write_json,
    fetch_with_retries,
    get_courtlistener_token,
    load_json,
    make_session,
    setup_logging,
    utc_now_iso,
)

STAGE = "06_fetch_complaint_text"
DOCKET_ENTRIES_URL = "https://www.courtlistener.com/api/rest/v4/docket-entries/"
POLITE_DELAY_SECONDS = 13.0  # matches the ~5/min limit observed on the search endpoint

FIELDNAMES = [
    "company", "docket_id", "case_name", "entry_number", "entry_date_filed",
    "entry_description", "recap_document_id", "has_plain_text", "plain_text_length",
    "page_count", "file_size", "sha1", "absolute_url", "filepath_ia",
    "complaint_text_path", "retrieved_at_utc",
]


def fetch_first_entry(session, docket_id: str, logger) -> dict | None:
    """Fetches docket entry 1 (standard for a federal civil complaint)."""
    url = f"{DOCKET_ENTRIES_URL}?docket={docket_id}&entry_number=1&format=json"
    resp = fetch_with_retries(session, url, logger)
    data = resp.json()
    results = data.get("results", [])
    return results[0] if results else None


def process_case(session, case: dict, out_dir: Path, logger) -> dict:
    docket_id = case["docket_id"]
    entry = fetch_first_entry(session, docket_id, logger)

    record = {
        "company": case["company"],
        "docket_id": docket_id,
        "case_name": case["case_name"],
        "entry_number": "",
        "entry_date_filed": "",
        "entry_description": "",
        "recap_document_id": "",
        "has_plain_text": False,
        "plain_text_length": 0,
        "page_count": "",
        "file_size": "",
        "sha1": "",
        "absolute_url": "",
        "filepath_ia": "",
        "complaint_text_path": "",
        "retrieved_at_utc": utc_now_iso(),
    }

    if entry is None:
        logger.warning("Docket %s: no entry_number=1 found", docket_id)
        return record

    record["entry_number"] = entry.get("entry_number", "")
    record["entry_date_filed"] = entry.get("date_filed", "")
    record["entry_description"] = entry.get("description", "")

    docs = entry.get("recap_documents", [])
    if not docs:
        logger.warning("Docket %s: entry 1 has no recap_documents", docket_id)
        return record

    doc = docs[0]
    plain_text = doc.get("plain_text") or ""
    record["recap_document_id"] = doc.get("id", "")
    record["has_plain_text"] = bool(plain_text)
    record["plain_text_length"] = len(plain_text)
    record["page_count"] = doc.get("page_count", "")
    record["file_size"] = doc.get("file_size", "")
    record["sha1"] = doc.get("sha1", "")
    record["absolute_url"] = doc.get("absolute_url", "")
    record["filepath_ia"] = doc.get("filepath_ia", "")

    if plain_text:
        out_dir.mkdir(parents=True, exist_ok=True)
        text_path = out_dir / f"{docket_id}.txt"
        text_path.write_text(plain_text, encoding="utf-8")
        record["complaint_text_path"] = str(text_path)
    else:
        logger.info(
            "Docket %s: no free plain_text available (would require PACER purchase, "
            "not performed by this script)", docket_id,
        )

    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Re-fetch cases already in the checkpoint")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    cases_path = DATA_FINAL / f"courtlistener_cases_{company_slug}.csv"
    if not cases_path.exists():
        logger.error("%s not found — run 05_fetch_courtlistener_cases.py first", cases_path)
        return 1

    with open(cases_path, newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    logger.info("Loaded %d cases for %s", len(cases), args.company)

    if args.dry_run:
        logger.info("[dry-run] would fetch docket entry 1 for %d cases", len(cases))
        return 0

    token = get_courtlistener_token()
    if not token:
        logger.error("No CourtListener API token found (see common.get_courtlistener_token)")
        return 1

    session = make_session()
    session.headers.update({"Authorization": f"Token {token}"})

    out_dir = DATA_RAW / "courtlistener" / "complaints" / company_slug
    checkpoint_path = DATA_INTERIM / f"complaint_fetch_checkpoint_{company_slug}.json"
    DATA_INTERIM.mkdir(parents=True, exist_ok=True)
    checkpoint = load_json(checkpoint_path, {})

    records = []
    free_text_count = 0
    for i, case in enumerate(cases):
        docket_id = case["docket_id"]
        if not args.force and docket_id in checkpoint:
            records.append(checkpoint[docket_id])
            if checkpoint[docket_id].get("has_plain_text") in (True, "True"):
                free_text_count += 1
            continue

        try:
            record = process_case(session, case, out_dir, logger)
        except Exception as exc:  # noqa: BLE001
            logger.error("Docket %s: failed: %s", docket_id, exc)
            record = {
                "company": case["company"], "docket_id": docket_id, "case_name": case["case_name"],
                "entry_number": "", "entry_date_filed": "", "entry_description": "",
                "recap_document_id": "", "has_plain_text": False, "plain_text_length": 0,
                "page_count": "", "file_size": "", "sha1": "", "absolute_url": "", "filepath_ia": "",
                "complaint_text_path": "", "retrieved_at_utc": utc_now_iso(),
            }

        records.append(record)
        checkpoint[docket_id] = record
        atomic_write_json(checkpoint_path, checkpoint)
        if record["has_plain_text"]:
            free_text_count += 1

        logger.info(
            "[%d/%d] docket %s: has_plain_text=%s (%d chars)",
            i + 1, len(cases), docket_id, record["has_plain_text"], record["plain_text_length"],
        )

        if i < len(cases) - 1:
            time.sleep(POLITE_DELAY_SECONDS)

    out_path = DATA_FINAL / f"courtlistener_complaints_{company_slug}.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for record in records:
            writer.writerow({k: record.get(k, "") for k in FIELDNAMES})
    tmp_path.replace(out_path)

    logger.info(
        "%s complete: %d/%d cases have free complaint text, written to %s",
        STAGE, free_text_count, len(records), out_path,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
