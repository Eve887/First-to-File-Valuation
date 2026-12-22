"""
Phase 3 prerequisite: fetch FDA's Orange Book data files (Products.txt,
Patent.txt, Exclusivity.txt), needed to map a PIV list row's NDA number to
its holder company — the key to narrowing CourtListener cases to real
candidates by (plaintiff company, timing) before reading any complaint text.

Usage:
    python src/07_fetch_orange_book.py [--dry-run]
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

from common import (
    DATA_RAW,
    FetchEvidence,
    fetch_with_retries,
    make_session,
    setup_logging,
    sha256_file,
    utc_now_iso,
    write_evidence_sidecar,
)

STAGE = "07_fetch_orange_book"
URL = "https://www.fda.gov/media/76860/download?attachment"
OUT_DIR = DATA_RAW / "orange_book"
ZIP_PATH = OUT_DIR / "orange_book.zip"
EXPECTED_MEMBERS = {"products.txt", "patent.txt", "exclusivity.txt"}


def validate_zip(path: Path, logger) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            bad = z.testzip()
            if bad:
                logger.error("Corrupt member in zip: %s", bad)
                return False
            if not EXPECTED_MEMBERS.issubset(names):
                logger.error("Missing expected members. Found %s, expected %s", names, EXPECTED_MEMBERS)
                return False
            return True
    except zipfile.BadZipFile as exc:
        logger.error("Not a valid zip file: %s", exc)
        return False


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    if args.dry_run:
        logger.info("[dry-run] would fetch %s -> %s", URL, ZIP_PATH)
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    session = make_session()
    resp = fetch_with_retries(session, URL, logger)

    tmp_path = ZIP_PATH.with_suffix(".zip.download_tmp")
    with open(tmp_path, "wb") as f:
        f.write(resp.content)

    new_hash = sha256_file(tmp_path)
    if ZIP_PATH.exists() and sha256_file(ZIP_PATH) == new_hash:
        logger.info("orange_book.zip unchanged since last fetch (sha256=%s)", new_hash[:12])
        tmp_path.unlink()
    else:
        tmp_path.replace(ZIP_PATH)

    if not validate_zip(ZIP_PATH, logger):
        logger.error("Downloaded file failed validation")
        return 1

    evidence = FetchEvidence(
        original_url=URL,
        local_path=str(ZIP_PATH),
        retrieval_timestamp_utc=utc_now_iso(),
        http_status=resp.status_code,
        content_type=resp.headers.get("Content-Type"),
        content_length=int(resp.headers.get("Content-Length") or len(resp.content)),
        sha256=sha256_file(ZIP_PATH),
    )
    write_evidence_sidecar(evidence)

    logger.info("Fetched and validated %s (%d bytes, sha256=%s)", ZIP_PATH.name, evidence.content_length, evidence.sha256[:12])
    return 0


if __name__ == "__main__":
    sys.exit(main())
