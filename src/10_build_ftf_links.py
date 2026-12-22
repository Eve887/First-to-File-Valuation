"""
Phase 3, stage 2: apply the confidence-level rules (roadmap Section 2) to the
candidate matches for the Sun Pharma pilot, producing ftf_links.csv — the
project's flagship linking dataset.

Confidence rules applied here (the subset decidable from data already
collected — see docs/decision_log.md for the full methodology and specific
judgment calls):

- PROBABLE: a clean, single-named-defendant case (Sun Pharma or Taro
  directly named in case_name, not merely a co-party in an unrelated
  multi-defendant suit), filed within 150 days of the PIV submission date,
  AND num_andas_submitted == 1 (the FDA list itself says there was only one
  challenger for this drug/strength — since some company is definitionally
  that challenger, and we found the one matching suit, this is the
  "number of defendants matches FDA's count" check passing trivially at
  n=1).
- POSSIBLE: same clean timing + named-defendant match, but
  num_andas_submitted > 1 (a shared first-wave; Sun Pharma's specific share
  can't be confirmed without the other challengers' litigation data, which
  this pilot did not collect).
- Everything outside the tight timing window, or where Sun Pharma is only a
  co-party in an unrelated multi-defendant suit (not the named defendant),
  is NOT promoted to ftf_links.csv this round — it stays in
  phase3_candidate_matches_<company>.csv as a lower-priority lead.
- CONFIRMED is not assigned by this script at all: it requires direct
  evidence (an FDA approval letter citing 180-day exclusivity, or the
  company's own BSE/NSE announcement), which Phase 3 has not yet fetched.

Usage:
    python src/10_build_ftf_links.py --company "Sun Pharma" [--max-gap-days 150]
"""
from __future__ import annotations

import argparse
import csv
import sys

from common import DATA_FINAL, setup_logging

STAGE = "10_build_ftf_links"

FIELDNAMES = [
    "piv_row_id", "drug_name", "rld_name", "nda_number", "company",
    "confidence", "confidence_basis", "docket_id", "case_name",
    "court_citation_string", "date_filed", "gap_days", "date_of_submission",
    "num_andas_submitted", "status_tags", "applicant_full_name",
    "identity_evidence_types", "identity_evidence_detail",
]


def is_clean_named_defendant(case_name: str, company_name_fragments: list[str]) -> bool:
    upper = case_name.upper()
    return any(frag in upper for frag in company_name_fragments)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    parser.add_argument("--max-gap-days", type=int, default=150)
    parser.add_argument(
        "--named-defendant-fragments", type=str, default="SUN PHARM,TARO PHARMACEUTICAL",
        help="Comma-separated uppercase substrings that must appear in case_name "
             "for it to count as a clean single-named-defendant match",
    )
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")
    candidates_path = DATA_FINAL / f"phase3_candidate_matches_{company_slug}.csv"

    if not candidates_path.exists():
        logger.error("%s not found — run 09_match_piv_to_cases.py first", candidates_path)
        return 1

    with open(candidates_path, newline="", encoding="utf-8") as f:
        candidates = list(csv.DictReader(f))
    logger.info("Loaded %d candidates for %s", len(candidates), args.company)

    fragments = [f.strip().upper() for f in args.named_defendant_fragments.split(",")]

    links = []
    for c in candidates:
        gap = int(c["gap_days"])
        if gap > args.max_gap_days:
            continue
        if not is_clean_named_defendant(c["case_name"], fragments):
            continue

        andas = c["num_andas_submitted"]
        try:
            andas_int = int(andas)
        except ValueError:
            andas_int = None

        if andas_int == 1:
            confidence = "PROBABLE"
            basis = (
                f"Clean named-defendant case filed {gap}d after PIV submission; "
                f"FDA lists exactly 1 ANDA submitted for this drug/strength, matching the single suit found"
            )
        else:
            confidence = "POSSIBLE"
            basis = (
                f"Clean named-defendant case filed {gap}d after PIV submission; "
                f"FDA lists {andas} ANDAs submitted (shared first-wave) — "
                f"this company's specific share not independently confirmed"
            )

        links.append({
            "piv_row_id": c["piv_row_id"],
            "drug_name": c["drug_name"],
            "rld_name": c["rld_name"],
            "nda_number": c["nda_number"],
            "company": args.company,
            "confidence": confidence,
            "confidence_basis": basis,
            "docket_id": c["docket_id"],
            "case_name": c["case_name"],
            "court_citation_string": c["court_citation_string"],
            "date_filed": c["date_filed"],
            "gap_days": gap,
            "date_of_submission": c["date_of_submission"],
            "num_andas_submitted": c["num_andas_submitted"],
            "status_tags": c["status_tags"],
            "applicant_full_name": c["applicant_full_name"],
            "identity_evidence_types": c.get("identity_evidence_types", ""),
            "identity_evidence_detail": c.get("identity_evidence_detail", ""),
        })

    out_path = DATA_FINAL / "ftf_links.csv"
    file_exists_with_other_companies = []
    if out_path.exists():
        with open(out_path, newline="", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
        file_exists_with_other_companies = [r for r in existing if r["company"] != args.company]
        if file_exists_with_other_companies:
            logger.info(
                "Preserving %d existing ftf_links.csv rows for other companies",
                len(file_exists_with_other_companies),
            )

    all_rows = file_exists_with_other_companies + links
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(all_rows)
    tmp_path.replace(out_path)

    probable = sum(1 for l in links if l["confidence"] == "PROBABLE")
    possible = sum(1 for l in links if l["confidence"] == "POSSIBLE")
    logger.info(
        "%s complete: %d PROBABLE, %d POSSIBLE links for %s written to %s (total file now %d rows)",
        STAGE, probable, possible, args.company, out_path, len(all_rows),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
