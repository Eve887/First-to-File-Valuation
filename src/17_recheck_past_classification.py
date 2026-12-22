"""
Phase 4 prep: recheck every PAST value_group row in ftf_links.csv against
Drugs@FDA (Applications.txt/Products.txt/Submissions.txt/MarketingStatus.txt)
and the NDC Directory (product.txt) -- the two authoritative source files
fetched by 16_fetch_fda_data_files.py into data/raw/fda/. From now on, ANDA
numbers, approval dates, tentative-vs-final approval, and marketing-start
dates come only from these files, never from web-search summaries (per
explicit instruction).

Rule applied: a row is PAST only if at least one competing ANDA for the
same active ingredient (any company) has BOTH (a) a final approval --
Submissions.txt shows a SubmissionStatus="AP" row for that ApplNo, not only
"TA" (Tentative Approval) -- AND (b) a marketing start date -- the NDC
Directory's product.txt has a STARTMARKETINGDATE for a product under that
ApplNo. Rows that don't meet both are moved back to FUTURE_LIKELY/
FUTURE_UNCLEAR (by confidence tier) and the reason is logged.

This script is read-only against ftf_links.csv -- it only REPORTS findings
(per-row evidence table + a verdict) to outputs/past_classification_recheck.md.
Applying any correction to ftf_links.csv/market_inputs_sun_pharma.csv is done
by hand afterward once the evidence is reviewed, per rules/data-quality.md
("Never Hide Uncertainty") -- this keeps the authoritative recheck auditable
on its own, separate from the correction it may motivate.

Usage:
    python src/17_recheck_past_classification.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from common import DATA_FINAL, DATA_RAW, OUTPUTS, setup_logging

STAGE = "17_recheck_past_classification"
FDA_DIR = DATA_RAW / "fda" / "drugsatfda"
NDC_DIR = DATA_RAW / "fda" / "ndc_directory"


def read_tsv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="latin-1") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def load_fda_data(logger):
    applications = read_tsv(FDA_DIR / "Applications.txt")
    products = read_tsv(FDA_DIR / "Products.txt")
    submissions = read_tsv(FDA_DIR / "Submissions.txt")
    marketing_status = read_tsv(FDA_DIR / "MarketingStatus.txt")
    ndc_products = read_tsv(NDC_DIR / "product.txt")

    logger.info(
        "Loaded Applications=%d Products=%d Submissions=%d MarketingStatus=%d NDC_products=%d",
        len(applications), len(products), len(submissions), len(marketing_status), len(ndc_products),
    )

    appl_type_by_no = {a["ApplNo"]: a["ApplType"] for a in applications}
    sponsor_by_no = {a["ApplNo"]: a["SponsorName"] for a in applications}

    submissions_by_appl: dict[str, list[dict]] = {}
    for s in submissions:
        submissions_by_appl.setdefault(s["ApplNo"], []).append(s)

    marketing_status_by_appl: dict[str, list[dict]] = {}
    for m in marketing_status:
        marketing_status_by_appl.setdefault(m["ApplNo"], []).append(m)

    ndc_by_appl: dict[str, list[dict]] = {}
    for n in ndc_products:
        appl_raw = (n.get("APPLICATIONNUMBER") or "").strip()
        if appl_raw.startswith(("NDA", "ANDA")):
            num = appl_raw.replace("ANDA", "").replace("NDA", "").strip().zfill(6)
            ndc_by_appl.setdefault(num, []).append(n)

    return {
        "appl_type_by_no": appl_type_by_no,
        "sponsor_by_no": sponsor_by_no,
        "products": products,
        "submissions_by_appl": submissions_by_appl,
        "marketing_status_by_appl": marketing_status_by_appl,
        "ndc_by_appl": ndc_by_appl,
    }


def final_approval_evidence(appl_no: str, fda: dict) -> tuple[bool, str]:
    subs = fda["submissions_by_appl"].get(appl_no, [])
    ap_rows = [s for s in subs if s.get("SubmissionStatus") == "AP"]
    ta_rows = [s for s in subs if s.get("SubmissionStatus") == "TA"]
    if ap_rows:
        dates = sorted(s.get("SubmissionStatusDate", "") for s in ap_rows if s.get("SubmissionStatusDate"))
        detail = f"Submissions.txt: {len(ap_rows)} AP (final-approved) submission(s), earliest {dates[0] if dates else '?'}"
        if ta_rows:
            detail += f" (also {len(ta_rows)} earlier TA/tentative row(s) -- later converted to final)"
        return True, detail
    if ta_rows:
        dates = sorted(s.get("SubmissionStatusDate", "") for s in ta_rows if s.get("SubmissionStatusDate"))
        return False, f"Submissions.txt: only TA (Tentative Approval) status found, no AP -- {len(ta_rows)} row(s), earliest {dates[0] if dates else '?'}"
    return False, "Submissions.txt: no AP or TA submission found for this ApplNo"


def marketing_start_evidence(appl_no: str, fda: dict) -> tuple[bool, str]:
    rows = fda["ndc_by_appl"].get(appl_no, [])
    dated = [r for r in rows if (r.get("STARTMARKETINGDATE") or "").strip()]
    if dated:
        dates = sorted(r["STARTMARKETINGDATE"] for r in dated)
        labelers = sorted(set(r.get("LABELERNAME", "") for r in dated))
        return True, f"NDC Directory: {len(dated)} listing(s) with STARTMARKETINGDATE, earliest {dates[0]}, labeler(s): {', '.join(labelers)}"
    if rows:
        return False, f"NDC Directory: {len(rows)} listing(s) found for this ApplNo, but none has a STARTMARKETINGDATE"
    return False, "NDC Directory: no product listing found for this ApplNo"


def find_competing_andas(nda_number: str, fda: dict) -> list[str]:
    """Finds ANDA ApplNos in Products.txt sharing an ActiveIngredient string
    with the given NDA number's own Products.txt rows."""
    nda_padded = nda_number.strip().zfill(6)
    own_ingredients = {
        p["ActiveIngredient"].strip().upper()
        for p in fda["products"]
        if p["ApplNo"] == nda_padded and p.get("ActiveIngredient")
    }
    if not own_ingredients:
        return []
    candidates = set()
    for p in fda["products"]:
        appl_no = p["ApplNo"]
        if fda["appl_type_by_no"].get(appl_no) != "ANDA":
            continue
        if p.get("ActiveIngredient", "").strip().upper() in own_ingredients:
            candidates.add(appl_no)
    return sorted(candidates)


def main() -> int:
    logger = setup_logging(STAGE)

    for p in (FDA_DIR / "Applications.txt", NDC_DIR / "product.txt"):
        if not p.exists():
            logger.error("%s not found -- run 16_fetch_fda_data_files.py first", p)
            return 1

    fda = load_fda_data(logger)

    links_path = DATA_FINAL / "ftf_links.csv"
    with open(links_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    report_lines = [
        "# PAST classification recheck (Drugs@FDA + NDC Directory, authoritative)",
        "",
        "Source of truth: `data/raw/fda/drugsatfda/` (Applications.txt, Products.txt, "
        "Submissions.txt, MarketingStatus.txt) and `data/raw/fda/ndc_directory/product.txt`, "
        "both fetched by `src/16_fetch_fda_data_files.py`. No web-search summaries used for "
        "any fact below.",
        "",
        "Rule: a row is PAST only if at least one competing ANDA (any company) for the same "
        "active ingredient has BOTH a final approval (Submissions.txt SubmissionStatus=AP, "
        "not only TA/tentative) AND a marketing start date (NDC Directory STARTMARKETINGDATE).",
        "",
    ]

    verdicts = []

    for row in rows:
        if row.get("value_group") != "PAST":
            continue

        nda = row["nda_number"]
        competing = find_competing_andas(nda, fda)

        report_lines += [
            f"## {row['piv_row_id']}",
            "",
            f"- NDA {nda} ({row['rld_name']}), confidence={row['confidence']}",
            f"- Competing ANDAs found (same ActiveIngredient string in Products.txt): "
            f"{', '.join(competing) if competing else 'NONE FOUND'}",
            "",
        ]

        any_qualifying = False
        best_detail = []
        for anda in competing:
            sponsor = fda["sponsor_by_no"].get(anda, "?")
            approved, approval_detail = final_approval_evidence(anda, fda)
            marketed, marketing_detail = marketing_start_evidence(anda, fda)
            qualifies = approved and marketed
            if qualifies:
                any_qualifying = True
            report_lines.append(
                f"  - ANDA {anda} ({sponsor}): {'QUALIFIES' if qualifies else 'does not qualify'}"
            )
            report_lines.append(f"    - {approval_detail}")
            report_lines.append(f"    - {marketing_detail}")
            best_detail.append((anda, sponsor, approved, marketed))
        report_lines.append("")

        verdict = "PAST (confirmed)" if any_qualifying else "NOT PAST -- move back"
        verdicts.append({
            "piv_row_id": row["piv_row_id"], "nda_number": nda,
            "confidence": row["confidence"], "verdict": verdict,
            "competing_andas": competing, "any_qualifying": any_qualifying,
        })
        report_lines.append(f"**Verdict: {verdict}**")
        report_lines.append("")

    report_path = OUTPUTS / "past_classification_recheck.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    confirmed = sum(1 for v in verdicts if v["any_qualifying"])
    not_past = sum(1 for v in verdicts if not v["any_qualifying"])
    logger.info(
        "%s complete: %d PAST rows checked, %d confirmed PAST, %d should move back. Report: %s",
        STAGE, len(verdicts), confirmed, not_past, report_path,
    )
    for v in verdicts:
        logger.info("  %s -> %s", v["piv_row_id"][:70], v["verdict"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
