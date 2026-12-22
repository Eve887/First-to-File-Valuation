"""
Phase 3, stage 4: apply 11_verify_links_with_complaints.py's findings to
produce a corrected ftf_links.csv.

Why this exists: checking the actual complaint text turned up a real,
confirmed flaw in 09_match_piv_to_cases.py's method, not just missing
corroboration. That script matches a PIV row to a case using (NDA-holder
name overlap) + (filing-date gap), with no check that the lawsuit is
actually about that specific drug. Reading the complaints themselves
proved several rows wrong, in two distinct ways (see docs/decision_log.md
for the full write-up, confirmed on 2026-11-28):

1. Token-overlap false company match: "RADIUS HEALTH INC" (Abaloparatide's
   real applicant) shares the generic token "HEALTH" with "BAUSCH HEALTH
   IRELAND LIMITED" (an unrelated plaintiff) -- CORPORATE_STOPWORDS in
   09_match_piv_to_cases.py doesn't cover common pharma-company words like
   "HEALTH". This pairs completely unrelated companies.
2. Right company, wrong lawsuit: when a plaintiff files SEPARATE suits
   against Sun Pharma over different drugs around the same time (e.g.
   Merck's Dificid suit, docket 69666637, filed near the PIV dates for
   unrelated Merck drugs Letermovir/Prevymis and Vericiguat/Verquvo), the
   date-gap + same-plaintiff heuristic fans one real suit out across every
   one of that plaintiff's PIV rows in the window, even though the
   complaint is only ever about one product (confirmed directly: docket
   69666637's complaint is entirely about DIFICID/fidaxomicin, ANDA
   220102 -- it never mentions Letermovir, Prevymis, Vericiguat, or
   Verquvo). The reverse also happens correctly sometimes -- docket
   14580064 really is a consolidated two-product suit (JARDIANCE +
   GLYXAMBI), so Empagliflozin and Empagliflozin+Linagliptin are genuine,
   while Synjardy/Synjardy XR and Nintedanib (Ofev) matched to the same
   docket are not mentioned anywhere in it and are false.

This script does not try to re-derive the correct case for a disproven row
(that needs the Phase 3 roadmap's full linking engine, not a pilot patch).
It only removes rows the complaint text actively DISPROVES, preserving them
with evidence in a separate disproven-links file rather than deleting them
outright (see rules/evidence-provenance: never discard evidence silently).
Rows with no complaint text available (NO_FREE_TEXT/NOT_FETCHED) are left
untouched -- absence of corroboration is not disproof.

Usage:
    python src/12_apply_complaint_corrections.py --company "Sun Pharma"
"""
from __future__ import annotations

import argparse
import csv
import sys

from common import DATA_FINAL, setup_logging

STAGE = "12_apply_complaint_corrections"

LINKS_FIELDNAMES = [
    "piv_row_id", "drug_name", "rld_name", "nda_number", "company",
    "confidence", "confidence_basis", "docket_id", "case_name",
    "court_citation_string", "date_filed", "gap_days", "date_of_submission",
    "num_andas_submitted", "status_tags", "applicant_full_name",
    "identity_evidence_types", "identity_evidence_detail",
    "complaint_verification_status",
]

DISPROVEN_FIELDNAMES = LINKS_FIELDNAMES + ["disproof_reason"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    links_path = DATA_FINAL / "ftf_links.csv"
    verified_path = DATA_FINAL / f"ftf_links_verified_{company_slug}.csv"
    for p in (links_path, verified_path):
        if not p.exists():
            logger.error("%s not found -- run the prerequisite stage first", p)
            return 1

    with open(links_path, newline="", encoding="utf-8") as f:
        all_links = list(csv.DictReader(f))
    with open(verified_path, newline="", encoding="utf-8") as f:
        verified = list(csv.DictReader(f))

    status_by_key = {(v["piv_row_id"], v["docket_id"]): v["verification_status"] for v in verified}

    kept = []
    disproven = []
    for row in all_links:
        if row["company"] != args.company:
            kept.append(row)  # not in scope for this company's correction pass
            continue

        status = status_by_key.get((row["piv_row_id"], row["docket_id"]), "NOT_VERIFIED")
        row["complaint_verification_status"] = status

        if status == "NOT_CONFIRMED":
            row["disproof_reason"] = (
                "Complaint text for this docket is available and mentions neither "
                f"the drug name ({row['drug_name']!r}), the brand/RLD name "
                f"({row['rld_name']!r}), nor the PIV row's NDA number "
                f"({row['nda_number']!r}) -- see outputs/link_verification_report_"
                f"{company_slug}.md and docs/decision_log.md (2026-11-28 entry)."
            )
            disproven.append(row)
        else:
            kept.append(row)

    out_path = DATA_FINAL / "ftf_links.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LINKS_FIELDNAMES)
        writer.writeheader()
        for r in kept:
            writer.writerow({k: r.get(k, "") for k in LINKS_FIELDNAMES})
    tmp_path.replace(out_path)

    if disproven:
        disproven_path = DATA_FINAL / f"ftf_links_disproven_{company_slug}.csv"
        tmp_disproven = disproven_path.with_suffix(disproven_path.suffix + ".tmp")
        with open(tmp_disproven, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=DISPROVEN_FIELDNAMES)
            writer.writeheader()
            for r in disproven:
                writer.writerow({k: r.get(k, "") for k in DISPROVEN_FIELDNAMES})
        tmp_disproven.replace(disproven_path)
        logger.info("Wrote %d disproven rows (preserved with evidence) to %s", len(disproven), disproven_path)

    logger.info(
        "%s complete: %d rows kept in ftf_links.csv (%d for %s), %d removed as "
        "complaint-disproven for %s",
        STAGE, len(kept), sum(1 for r in kept if r["company"] == args.company),
        args.company, len(disproven), args.company,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
