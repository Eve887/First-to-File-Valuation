"""
Phase 1, stage 1: download the current FDA Paragraph IV Patent Certifications
list in both Excel and PDF form, preserving full retrieval evidence.

Usage:
    python src/01_fetch_piv_sources.py [--dry-run]

Exit codes:
    0 - at least one of Excel/PDF downloaded and validated successfully
    1 - both downloads failed (blocking failure for downstream stages)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common import (
    DATA_RAW,
    FetchEvidence,
    fetch_with_retries,
    make_session,
    setup_logging,
    sha256_file,
    utc_now_iso,
    validate_pdf,
    validate_xlsx,
    write_evidence_sidecar,
)

STAGE = "01_fetch_piv_sources"

SOURCES = {
    "excel": {
        "url": "https://www.fda.gov/media/194880/download?attachment",
        "filename": "piv_list_current.xlsx",
    },
    "pdf": {
        "url": "https://www.fda.gov/media/166048/download?attachment",
        "filename": "piv_list_current.pdf",
    },
}

CURRENT_DIR = DATA_RAW / "current"


def fetch_one(kind: str, url: str, filename: str, dry_run: bool, logger) -> bool:
    dest_path = CURRENT_DIR / filename

    if dry_run:
        logger.info("[dry-run] would fetch %s -> %s", url, dest_path)
        return True

    CURRENT_DIR.mkdir(parents=True, exist_ok=True)
    session = make_session()
    try:
        resp = fetch_with_retries(session, url, logger)
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to fetch %s (%s): %s", kind, url, exc)
        return False

    content_type = resp.headers.get("Content-Type")
    content_length = resp.headers.get("Content-Length")

    retrieval_ts = utc_now_iso()
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".download_tmp")
    with open(tmp_path, "wb") as f:
        f.write(resp.content)

    new_hash = sha256_file(tmp_path)

    if dest_path.exists():
        existing_hash = sha256_file(dest_path)
        if existing_hash == new_hash:
            logger.info("%s unchanged since last fetch (sha256=%s); keeping existing file", filename, new_hash[:12])
            tmp_path.unlink()
            # Still refresh the evidence sidecar so retrieval_timestamp reflects this check.
            evidence = FetchEvidence(
                original_url=url,
                local_path=str(dest_path),
                retrieval_timestamp_utc=retrieval_ts,
                http_status=resp.status_code,
                content_type=content_type,
                content_length=int(content_length) if content_length else None,
                sha256=new_hash,
            )
            write_evidence_sidecar(evidence)
        else:
            versioned_path = dest_path.with_name(
                f"{dest_path.stem}_{retrieval_ts.replace(':', '').replace('-', '')}{dest_path.suffix}"
            )
            dest_path.rename(versioned_path)
            logger.warning(
                "%s changed since last fetch; preserved prior version as %s",
                filename, versioned_path.name,
            )
            tmp_path.replace(dest_path)
    else:
        tmp_path.replace(dest_path)

    is_valid = validate_xlsx(dest_path, logger) if kind == "excel" else validate_pdf(dest_path, logger)
    if not is_valid:
        logger.error("%s failed content validation after download; not treating as success", filename)
        return False

    evidence = FetchEvidence(
        original_url=url,
        local_path=str(dest_path),
        retrieval_timestamp_utc=retrieval_ts,
        http_status=resp.status_code,
        content_type=content_type,
        content_length=int(content_length) if content_length else None,
        sha256=sha256_file(dest_path),
    )
    write_evidence_sidecar(evidence)
    logger.info("Fetched and validated %s (%s bytes, sha256=%s)", filename, evidence.content_length, evidence.sha256[:12])
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print planned downloads without fetching")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    logger.info("Starting %s (dry_run=%s)", STAGE, args.dry_run)

    results = {}
    for kind, spec in SOURCES.items():
        results[kind] = fetch_one(kind, spec["url"], spec["filename"], args.dry_run, logger)

    succeeded = [k for k, ok in results.items() if ok]
    failed = [k for k, ok in results.items() if not ok]

    if failed:
        logger.warning("Failed sources: %s", failed)
    logger.info("Succeeded sources: %s", succeeded)

    if not succeeded and not args.dry_run:
        logger.error("Both Excel and PDF downloads failed — blocking failure")
        return 1

    logger.info("%s complete", STAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
