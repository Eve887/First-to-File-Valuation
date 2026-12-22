"""
Phase 3, stage 5: ingest manually-purchased PACER complaint PDFs for dockets
that had no free RECAP plain text (06_fetch_complaint_text.py deliberately
never buys these), then rerun the pipeline so the newly-available text can
feed into ftf_links.csv.

Workflow:
1. Buy a docket's complaint on PACER yourself (this script never does this —
   see docs/decision_log.md's PACER-candidate table for which dockets/courts
   are missing free text).
2. Save the PDF as data/raw/pacer/<company_slug>/<docket_id>.pdf
   (e.g. data/raw/pacer/sun_pharma/63103509.pdf).
3. Run: python src/13_ingest_pacer_pdfs.py --company "Sun Pharma"

Why this reruns 09/10, not just 11/12: 09_match_piv_to_cases.py's
drug-identity gate (added 2026-11-28) decides, at candidate-generation
time, whether a (PIV row, case) pair is even written to
phase3_candidate_matches_<company>.csv at all. The 10 PIV rows this script
exists for were dropped there — not kept-but-unverified in ftf_links.csv —
because they had no complaint text, no matching entry description, and no
matching Orange Book patent citation. Rerunning only 11/12 would check
rows already in ftf_links.csv and find nothing different, since these rows
aren't there to recheck. New PACER text only matters if 09 sees it when
regenerating candidates, so this script reruns 09 -> 10 -> 11 -> 12 -> 14,
in that order, stopping on the first non-zero exit code. All five stages
are local/offline (no network calls), so rerunning the full chain costs
well under a second. 14 has to rerun too, not just 09-12: 10 rewrites
ftf_links.csv from scratch, which would otherwise silently drop the
first-filer evidence columns 14 previously added for every untouched row.

For each matching PDF found, this validates it's a real PDF (header +
%%EOF trailer, not a truncated download), extracts text with pdfplumber
(already used elsewhere in this project — see src/piv_parsing.py), and
updates the shared checkpoint (data/interim/complaint_fetch_checkpoint_
<company>.json) AND data/final/courtlistener_complaints_<company>.csv
(06_fetch_complaint_text.py's declared final output, which is what 09
actually reads) so 09 sees the new text without any code change there.

Provenance: PACER-purchased text is never made indistinguishable from free
RECAP text (rules/evidence-provenance.md -- "never make OCR-derived text
indistinguishable from high-confidence native text" applies equally here).
Each ingested docket gets a sidecar `<docket_id>.pacer_meta.json` (source
PDF path, its SHA-256, extraction timestamp, extractor, page/char counts),
and the checkpoint entry gets `text_source: "pacer_purchase"` plus the same
metadata, distinct from 06_fetch_complaint_text.py's own entries (which
have no `text_source` key at all -- their implicit source is free RECAP
text). Existing has_plain_text=True entries are never overwritten, even if
a same-named PDF is dropped in by mistake -- free text stays the record of
record.

Usage:
    python src/13_ingest_pacer_pdfs.py --company "Sun Pharma" [--pacer-dir PATH] [--dry-run] [--skip-rerun]
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path

from common import (
    DATA_FINAL,
    DATA_INTERIM,
    DATA_RAW,
    atomic_write_json,
    load_json,
    setup_logging,
    sha256_file,
    utc_now_iso,
    validate_pdf,
)

STAGE = "13_ingest_pacer_pdfs"
MIN_EXTRACTED_CHARS = 200  # below this, treat extraction as failed rather than "just a short complaint"

COMPLAINTS_CSV_FIELDNAMES = [
    "company", "docket_id", "case_name", "entry_number", "entry_date_filed",
    "entry_description", "recap_document_id", "has_plain_text", "plain_text_length",
    "page_count", "file_size", "sha1", "absolute_url", "filepath_ia",
    "complaint_text_path", "retrieved_at_utc",
]

DOWNSTREAM_STAGES = [
    "09_match_piv_to_cases.py",
    "10_build_ftf_links.py",
    "11_verify_links_with_complaints.py",
    "12_apply_complaint_corrections.py",
    "14_apply_first_filer_evidence.py",
]


def extract_pdf_text(pdf_path: Path, logger) -> tuple[str, int]:
    import pdfplumber

    pages_text = []
    with pdfplumber.open(pdf_path) as pdf:
        page_count = len(pdf.pages)
        for page in pdf.pages:
            pages_text.append(page.extract_text() or "")
    return "\n".join(pages_text), page_count


def rewrite_complaints_csv(company_slug: str, checkpoint: dict, logger) -> None:
    """09_match_piv_to_cases.py reads data/final/courtlistener_complaints_<company>.csv,
    not the checkpoint directly -- keep it in sync after any checkpoint update."""
    out_path = DATA_FINAL / f"courtlistener_complaints_{company_slug}.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COMPLAINTS_CSV_FIELDNAMES)
        writer.writeheader()
        for entry in checkpoint.values():
            writer.writerow({k: entry.get(k, "") for k in COMPLAINTS_CSV_FIELDNAMES})
    tmp_path.replace(out_path)
    logger.info("Rewrote %s from the updated checkpoint", out_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    parser.add_argument(
        "--pacer-dir", type=str, default=None,
        help="Directory containing <docket_id>.pdf files (default: data/raw/pacer/<company_slug>)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--skip-rerun", action="store_true",
        help="Ingest PDFs but don't automatically rerun 09/10/11/12 afterward",
    )
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    pacer_dir = Path(args.pacer_dir) if args.pacer_dir else DATA_RAW / "pacer" / company_slug
    pacer_dir.mkdir(parents=True, exist_ok=True)

    checkpoint_path = DATA_INTERIM / f"complaint_fetch_checkpoint_{company_slug}.json"
    checkpoint = load_json(checkpoint_path, {})
    if not checkpoint:
        logger.error("%s not found or empty -- run 06_fetch_complaint_text.py first", checkpoint_path)
        return 1

    text_out_dir = DATA_RAW / "courtlistener" / "complaints" / company_slug

    pdf_files = sorted(pacer_dir.glob("*.pdf"))
    logger.info("Found %d PDF(s) in %s", len(pdf_files), pacer_dir)

    if args.dry_run:
        for pdf_path in pdf_files:
            docket_id = pdf_path.stem
            already_free = checkpoint.get(docket_id, {}).get("has_plain_text") in (True, "True")
            logger.info(
                "[dry-run] %s -> docket %s (already has free text: %s)",
                pdf_path.name, docket_id, already_free,
            )
        return 0

    ingested = 0
    skipped_already_free = 0
    failed_validation = 0
    failed_extraction = 0
    unmatched_docket = 0

    for pdf_path in pdf_files:
        docket_id = pdf_path.stem
        if docket_id not in checkpoint:
            logger.warning(
                "%s: filename stem %s is not a known docket_id in the checkpoint -- skipping "
                "(expected filename convention: <docket_id>.pdf)", pdf_path.name, docket_id,
            )
            unmatched_docket += 1
            continue

        existing = checkpoint[docket_id]
        if existing.get("has_plain_text") in (True, "True"):
            logger.info("Docket %s already has free RECAP text -- skipping %s", docket_id, pdf_path.name)
            skipped_already_free += 1
            continue

        if not validate_pdf(pdf_path, logger):
            failed_validation += 1
            continue

        text, page_count = extract_pdf_text(pdf_path, logger)
        if len(text.strip()) < MIN_EXTRACTED_CHARS:
            logger.error(
                "Docket %s: extracted only %d chars from %s (threshold %d) -- treating as "
                "extraction failure, not a successful ingest (could be a scanned/image-only PDF "
                "needing OCR, which this script does not perform)",
                docket_id, len(text.strip()), pdf_path.name, MIN_EXTRACTED_CHARS,
            )
            failed_extraction += 1
            continue

        text_out_dir.mkdir(parents=True, exist_ok=True)
        text_path = text_out_dir / f"{docket_id}.txt"
        text_path.write_text(text, encoding="utf-8")

        pdf_sha256 = sha256_file(pdf_path)
        ingested_at = utc_now_iso()
        meta = {
            "docket_id": docket_id,
            "source_pdf_path": str(pdf_path),
            "source_pdf_sha256": pdf_sha256,
            "extractor": "pdfplumber",
            "page_count": page_count,
            "char_count": len(text),
            "ingested_at_utc": ingested_at,
        }
        atomic_write_json(text_out_dir / f"{docket_id}.pacer_meta.json", meta)

        checkpoint[docket_id] = {
            **existing,
            "has_plain_text": True,
            "plain_text_length": len(text),
            "complaint_text_path": str(text_path),
            "text_source": "pacer_purchase",
            "pacer_pdf_sha256": pdf_sha256,
            "pacer_ingested_at_utc": ingested_at,
        }
        atomic_write_json(checkpoint_path, checkpoint)

        logger.info(
            "Docket %s: ingested %s (%d pages, %d chars)", docket_id, pdf_path.name, page_count, len(text),
        )
        ingested += 1

    logger.info(
        "%s complete: %d ingested, %d already had free text, %d failed PDF validation, "
        "%d failed text extraction, %d unmatched filenames",
        STAGE, ingested, skipped_already_free, failed_validation, failed_extraction, unmatched_docket,
    )

    if ingested == 0:
        logger.info("Nothing new ingested -- not rerunning the pipeline")
        return 0

    rewrite_complaints_csv(company_slug, checkpoint, logger)

    if args.skip_rerun:
        logger.info("--skip-rerun set -- not rerunning 09/10/11/12 (run them manually)")
        return 0

    links_path = DATA_FINAL / "ftf_links.csv"
    piv_row_ids_before = set()
    if links_path.exists():
        with open(links_path, newline="", encoding="utf-8") as f:
            piv_row_ids_before = {r["piv_row_id"] for r in csv.DictReader(f) if r["company"] == args.company}

    for stage_script in DOWNSTREAM_STAGES:
        script_path = Path(__file__).resolve().parent / stage_script
        logger.info("Rerunning %s --company %s", stage_script, args.company)
        result = subprocess.run([sys.executable, str(script_path), "--company", args.company])
        if result.returncode != 0:
            logger.error("%s exited with code %d -- stopping, not running further stages", stage_script, result.returncode)
            return 1

    with open(links_path, newline="", encoding="utf-8") as f:
        piv_row_ids_after = {r["piv_row_id"] for r in csv.DictReader(f) if r["company"] == args.company}

    newly_added = sorted(piv_row_ids_after - piv_row_ids_before)
    newly_removed = sorted(piv_row_ids_before - piv_row_ids_after)
    logger.info(
        "%s: pipeline rerun complete. ftf_links.csv went from %d to %d rows for %s. "
        "Newly added: %s. Newly removed: %s.",
        STAGE, len(piv_row_ids_before), len(piv_row_ids_after), args.company,
        newly_added or "none", newly_removed or "none",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
