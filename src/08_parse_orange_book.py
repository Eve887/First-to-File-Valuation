"""
Phase 3 prerequisite: parse Orange Book Products.txt and Patent.txt (tilde-
delimited) into data/final/orange_book_products.csv and
orange_book_patents.csv, normalizing Appl_No to match piv_list.csv's
nda_number (Orange Book zero-pads to 6 digits; the PIV list does not).

Usage:
    python src/08_parse_orange_book.py
"""
from __future__ import annotations

import csv
import io
import sys
import zipfile
from pathlib import Path

from common import DATA_FINAL, DATA_RAW, setup_logging

STAGE = "08_parse_orange_book"
ZIP_PATH = DATA_RAW / "orange_book" / "orange_book.zip"


def read_member(zip_path: Path, member: str) -> list[dict]:
    with zipfile.ZipFile(zip_path) as z:
        with z.open(member) as f:
            text = f.read().decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text), delimiter="~")
    return list(reader)


def normalize_appl_no(appl_no: str) -> str:
    """Strips leading zeros so '020977' matches piv_list.csv's '20977'."""
    return appl_no.lstrip("0") or "0"


def main() -> int:
    logger = setup_logging(STAGE)

    if not ZIP_PATH.exists():
        logger.error("%s not found — run 07_fetch_orange_book.py first", ZIP_PATH)
        return 1

    products = read_member(ZIP_PATH, "products.txt")
    logger.info("Read %d product rows from products.txt", len(products))

    for p in products:
        p["appl_no_normalized"] = normalize_appl_no(p["Appl_No"])

    DATA_FINAL.mkdir(parents=True, exist_ok=True)
    products_out = DATA_FINAL / "orange_book_products.csv"
    fieldnames = list(products[0].keys())
    tmp_path = products_out.with_suffix(products_out.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(products)
    tmp_path.replace(products_out)
    logger.info("Wrote %d rows to %s", len(products), products_out)

    patents = read_member(ZIP_PATH, "patent.txt")
    for p in patents:
        p["appl_no_normalized"] = normalize_appl_no(p["Appl_No"])
    patents_out = DATA_FINAL / "orange_book_patents.csv"
    fieldnames = list(patents[0].keys())
    tmp_path = patents_out.with_suffix(patents_out.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(patents)
    tmp_path.replace(patents_out)
    logger.info("Wrote %d rows to %s", len(patents), patents_out)

    # Quick integrity check: NDA (Appl_Type=N) applicants should be ~unique per appl_no_normalized
    nda_rows = [p for p in products if p["Appl_Type"] == "N"]
    from collections import defaultdict
    applicants_by_nda = defaultdict(set)
    for p in nda_rows:
        applicants_by_nda[p["appl_no_normalized"]].add(p["Applicant_Full_Name"])
    multi_applicant_ndas = {k: v for k, v in applicants_by_nda.items() if len(v) > 1}
    logger.info(
        "NDA numbers with more than one distinct Applicant_Full_Name: %d (sample: %s)",
        len(multi_applicant_ndas), dict(list(multi_applicant_ndas.items())[:3]),
    )

    logger.info("%s complete", STAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
