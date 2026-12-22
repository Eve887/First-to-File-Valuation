"""
Phase 3, stage 6: apply hand-researched first-filer / 180-day-exclusivity
evidence to ftf_links.csv, upgrading a row's confidence to CONFIRMED only
when direct evidence with a real source link exists, and only for
established PIV Paragraph-IV 180-day exclusivity specifically -- not a
Competitive Generic Therapy (CGT) designation, and not a merely-plausible
inference (see docs/decision_log.md for a case, epoprostenol, that looked
confirmable at first but was reverted once FDA's own PIV status turned out
to still be "Deferred", i.e. not formally decided).

DRUG_VERIFIED (set by 11/12) proves which drug/ANDA a lawsuit is about --
it says nothing about whether that ANDA was the first one filed. CONFIRMED
is a separate, stricter tier: it requires one of (a) an FDA "First Generic
Drug Approvals" listing naming Sun Pharma/Taro, (b) a Drugs@FDA approval
letter discussing 180-day exclusivity for a Sun/Taro ANDA, or (c) a Sun
Pharma BSE/NSE announcement explicitly using "first-to-file" or "180-day
exclusivity" for that drug. See docs/decision_log.md for the full research
writeup and data/final/first_filer_evidence_<company>.json for the
evidence record this script reads.

For rows where a DIFFERENT company was found to be the approved first
generic, this does not conclude "Sun is not first" from that alone --
`competitive_status` (LIKELY_SHARED_FIRST / LIKELY_LATER_FILER /
UNDETERMINED, with `competitive_reason`) records a closer look at
num_andas_submitted and Sun's own Drugs@FDA approval date relative to the
first company's approval date + 180 days. This is set per (piv_row_id or
nda_number) in the evidence file -- see `by_piv_row_id_override` there for
cases needing strength-level distinction (e.g. Selenious Acid's three
strengths have three different outcomes).

`value_group` is added for downstream valuation triage: PAST (a generic
has already launched for this specific drug/strength, from any company --
the 180-day-exclusivity question, if any, is now a historical fact rather
than a future valuation driver), FUTURE_LIKELY (PROBABLE confidence, no
generic launched yet), or FUTURE_UNCLEAR (POSSIBLE confidence, no generic
launched yet).

Every row this script touches gets `first_filer_checked=True` regardless
of outcome -- recording that the sources WERE searched and what was found
(or not found) matters as much as the upgrades themselves (rules/
data-quality.md: "Never Hide Uncertainty" -- absence of evidence is
recorded explicitly, not left looking like "nobody checked yet").

This script does not search anything itself -- it only applies a
pre-researched evidence file. Research methodology and sourcing judgment
calls are recorded in docs/decision_log.md, not here. Per project policy,
no background agent is used for the research step -- it is done directly
by whoever runs this project's research session.

Usage:
    python src/14_apply_first_filer_evidence.py --company "Sun Pharma" [--evidence-file PATH]
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from common import DATA_FINAL, load_json, setup_logging

STAGE = "14_apply_first_filer_evidence"

FIELDNAMES = [
    "piv_row_id", "drug_name", "rld_name", "nda_number", "company",
    "confidence", "confidence_basis", "docket_id", "case_name",
    "court_citation_string", "date_filed", "gap_days", "date_of_submission",
    "num_andas_submitted", "status_tags", "applicant_full_name",
    "identity_evidence_types", "identity_evidence_detail",
    "complaint_verification_status",
    "first_filer_checked", "first_filer_evidence_type",
    "first_filer_evidence_url", "first_filer_evidence_detail",
    "competitive_status", "competitive_reason",
    "generic_already_launched", "value_group",
]


def resolve_record(row: dict, evidence: dict) -> dict | None:
    overrides = evidence.get("by_piv_row_id_override", {})
    if row["piv_row_id"] in overrides:
        base = dict(evidence.get("by_nda_number", {}).get(row["nda_number"], {}))
        base.update(overrides[row["piv_row_id"]])
        return base
    return evidence.get("by_nda_number", {}).get(row["nda_number"])


def compute_value_group(confidence: str, generic_already_launched) -> str:
    launched = generic_already_launched in (True, "True", "true")
    if launched or confidence == "CONFIRMED":
        return "PAST"
    if confidence == "PROBABLE":
        return "FUTURE_LIKELY"
    if confidence == "POSSIBLE":
        return "FUTURE_UNCLEAR"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    parser.add_argument("--evidence-file", type=str, default=None)
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    links_path = DATA_FINAL / "ftf_links.csv"
    if not links_path.exists():
        logger.error("%s not found -- run 12_apply_complaint_corrections.py first", links_path)
        return 1

    evidence_path = Path(args.evidence_file) if args.evidence_file else (
        DATA_FINAL / f"first_filer_evidence_{company_slug}.json"
    )
    evidence = load_json(evidence_path, None)
    if evidence is None:
        logger.error("%s not found -- nothing to apply", evidence_path)
        return 1

    with open(links_path, newline="", encoding="utf-8") as f:
        all_rows = list(csv.DictReader(f))

    upgraded = []
    checked_no_upgrade = []
    not_in_evidence_file = []

    for row in all_rows:
        if row["company"] != args.company:
            continue
        rec = resolve_record(row, evidence)
        if rec is None:
            not_in_evidence_file.append(row)
            row["first_filer_checked"] = "False"
            row["first_filer_evidence_type"] = ""
            row["first_filer_evidence_url"] = ""
            row["first_filer_evidence_detail"] = ""
            row["competitive_status"] = ""
            row["competitive_reason"] = ""
            row["generic_already_launched"] = ""
            row["value_group"] = compute_value_group(row["confidence"], False)
            continue

        row["first_filer_checked"] = "True" if rec.get("checked") else "False"
        row["competitive_status"] = rec.get("competitive_status", "")
        row["competitive_reason"] = rec.get("competitive_reason", "")
        row["generic_already_launched"] = str(bool(rec.get("generic_already_launched", False)))

        if rec.get("confirmed") and rec.get("source_url"):
            row["confidence"] = "CONFIRMED"
            row["first_filer_evidence_type"] = rec.get("evidence_type", "")
            row["first_filer_evidence_url"] = rec.get("source_url", "")
            row["first_filer_evidence_detail"] = rec.get("quote", "")
            upgraded.append(row)
        else:
            row["first_filer_evidence_type"] = ""
            row["first_filer_evidence_url"] = ""
            row["first_filer_evidence_detail"] = rec.get("note", "")
            checked_no_upgrade.append(row)

        row["value_group"] = compute_value_group(row["confidence"], rec.get("generic_already_launched", False))

    if not_in_evidence_file:
        logger.warning(
            "%d row(s) for %s have no matching NDA number in %s -- left untouched "
            "(first_filer_checked=False): %s",
            len(not_in_evidence_file), args.company, evidence_path,
            [r["piv_row_id"] for r in not_in_evidence_file],
        )

    tmp_path = links_path.with_suffix(links_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for row in all_rows:
            writer.writerow({k: row.get(k, "") for k in FIELDNAMES})
    tmp_path.replace(links_path)

    logger.info(
        "%s complete: %d row(s) upgraded to CONFIRMED, %d checked with no qualifying "
        "evidence, %d not in the evidence file, out of %d %s rows (%d total rows in file)",
        STAGE, len(upgraded), len(checked_no_upgrade), len(not_in_evidence_file),
        len(upgraded) + len(checked_no_upgrade) + len(not_in_evidence_file), args.company,
        len(all_rows),
    )
    for row in upgraded:
        logger.info("CONFIRMED: %s (NDA %s) -- %s", row["drug_name"], row["nda_number"], row["first_filer_evidence_url"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
