"""
Phase 4 prep: fetch FDA's two authoritative source-of-truth data sets this
project now requires for ANDA approval status, approval dates, and
marketing-start dates -- replacing any web-search-summary claims about these
facts (per explicit instruction: ANDA numbers, approval dates, tentative vs
final approval, and marketing start dates come only from these files from
now on).

1. Drugs@FDA Data Files (Applications.txt, Products.txt, Submissions.txt,
   MarketingStatus.txt, and lookup tables) -- https://www.fda.gov/drugs/
   drug-approvals-and-databases/drugsfda-data-files
2. NDC Directory product file (product.txt, package.txt) --
   https://www.fda.gov/drugs/drug-approvals-and-databases/
   national-drug-code-directory

Usage:
    python src/16_fetch_fda_data_files.py [--dry-run]
"""
from __future__ import annotations

import argparse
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

STAGE = "16_fetch_fda_data_files"
OUT_DIR = DATA_RAW / "fda"

SOURCES = [
    {
        "name": "drugsatfda",
        "url": "https://www.fda.gov/media/89850/download?attachment",
        "zip_path": OUT_DIR / "drugsatfda.zip",
        "expected_members_lower": {"applications.txt", "products.txt", "submissions.txt", "marketingstatus.txt"},
    },
    {
        "name": "ndc_directory",
        "url": "https://www.accessdata.fda.gov/cder/ndctext.zip",
        "zip_path": OUT_DIR / "ndctext.zip",
        "expected_members_lower": {"product.txt", "package.txt"},
    },
]


def validate_zip(path: Path, expected_members_lower: set[str], logger) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            names_lower = {n.lower() for n in z.namelist()}
            bad = z.testzip()
            if bad:
                logger.error("Corrupt member in zip: %s", bad)
                return False
            if not expected_members_lower.issubset(names_lower):
                logger.error("Missing expected members. Found %s, expected %s", names_lower, expected_members_lower)
                return False
            return True
    except zipfile.BadZipFile as exc:
        logger.error("Not a valid zip file: %s", exc)
        return False


def fetch_one(source: dict, logger) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    session = make_session()
    resp = fetch_with_retries(session, source["url"], logger)

    zip_path: Path = source["zip_path"]
    tmp_path = zip_path.with_suffix(".zip.download_tmp")
    with open(tmp_path, "wb") as f:
        f.write(resp.content)

    new_hash = sha256_file(tmp_path)
    if zip_path.exists() and sha256_file(zip_path) == new_hash:
        logger.info("%s unchanged since last fetch (sha256=%s)", zip_path.name, new_hash[:12])
        tmp_path.unlink()
    else:
        tmp_path.replace(zip_path)

    if not validate_zip(zip_path, source["expected_members_lower"], logger):
        logger.error("Downloaded file failed validation: %s", zip_path)
        return 1

    evidence = FetchEvidence(
        original_url=source["url"],
        local_path=str(zip_path),
        retrieval_timestamp_utc=utc_now_iso(),
        http_status=resp.status_code,
        content_type=resp.headers.get("Content-Type"),
        content_length=int(resp.headers.get("Content-Length") or len(resp.content)),
        sha256=sha256_file(zip_path),
    )
    write_evidence_sidecar(evidence)

    logger.info(
        "Fetched and validated %s (%d bytes, sha256=%s)",
        zip_path.name, evidence.content_length, evidence.sha256[:12],
    )

    extract_dir = OUT_DIR / source["name"]
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(extract_dir)
    logger.info("Extracted %s to %s", zip_path.name, extract_dir)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    if args.dry_run:
        for s in SOURCES:
            logger.info("[dry-run] would fetch %s -> %s", s["url"], s["zip_path"])
        return 0

    rc = 0
    for s in SOURCES:
        rc |= fetch_one(s, logger)
    return rc


if __name__ == "__main__":
    sys.exit(main())
