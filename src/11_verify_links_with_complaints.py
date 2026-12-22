"""
Phase 3, stage 3: independently verify each ftf_links.csv row's drug identity
against the actual complaint text (06_fetch_complaint_text.py's output),
instead of relying only on Orange Book + filing-date proximity (09/10's
method). This is the gap flagged in docs/decision_log.md ("No drug-identity
confirmation from complaint text").

For each linked docket with free RECAP plain text, this checks whether the
PIV row's drug name or brand (RLD) name actually appears in that complaint,
and best-effort extracts any ANDA/NDA numbers cited near "ANDA"/"NDA"
mentions as corroborating evidence. ANDA-number extraction is regex-based
and not authoritative on its own (complaints use varied phrasing, e.g.
'(“ANDA”) No. 217962', and multi-defendant suits cite other
companies' ANDA numbers too).

VERIFICATION RULE (fixed 2026-11-29): a row is DRUG_VERIFIED only if the
BRAND/RLD name or the PIV row's own NDA number is found -- a bare
ingredient-name (drug_name) match alone is NOT sufficient. Confirmed case
that motivated this: the Tazarotene/Arazlo PIV row matched docket 63888425
on the ingredient name "Tazarotene" alone, but that complaint is entirely
about Duobrii (Bausch's halobetasol propionate/tazarotene COMBINATION
lotion, a different NDA) -- it never mentions Arazlo or Arazlo's NDA
211882. A shared ingredient name is not specific enough to identify which
product is actually in suit when more than one marketed product contains
it. drug_name_matched is still recorded in the output for visibility, it
just no longer drives the DRUG_VERIFIED/NOT_CONFIRMED decision by itself.

This script does not change any row's confidence tier (PROBABLE/POSSIBLE
stay as 10_build_ftf_links.py set them). The verification_status this
script assigns is DRUG_VERIFIED, not CONFIRMED -- complaint text proves
which drug/ANDA the lawsuit is about, not first-filer status. CONFIRMED is
reserved for rows with direct first-filer evidence (an FDA First Generic
Drug Approval listing, a Drugs@FDA approval letter, or a Sun Pharma
BSE/NSE announcement citing "first-to-file"/"180-day exclusivity"), which
this script doesn't look for -- see docs/decision_log.md. It only adds
verification evidence columns so a human reviewer can see which links the
complaint text supports, contradicts, or can't speak to.

Usage:
    python src/11_verify_links_with_complaints.py --company "Sun Pharma"
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

from common import DATA_FINAL, DATA_INTERIM, OUTPUTS, load_json, setup_logging

STAGE = "11_verify_links_with_complaints"

ANDA_RE = re.compile(r"(?<![A-Za-z])ANDA[^\n]{0,20}?No\.?\s*(\d{5,7})", re.IGNORECASE)
NDA_RE = re.compile(r"(?<![A-Za-z])NDA[^\n]{0,20}?No\.?\s*(\d{5,7})", re.IGNORECASE)

OUT_FIELDNAMES = [
    "piv_row_id", "drug_name", "rld_name", "nda_number", "company", "confidence",
    "docket_id", "case_name", "verification_status", "drug_name_matched",
    "brand_name_matched", "nda_number_cited_in_complaint", "anda_numbers_found",
    "other_nda_numbers_found", "complaint_text_path",
]


def strip_parenthetical(name: str) -> str:
    """'Zepbound (Autoinjector)' -> 'Zepbound' -- parentheticals are dosage-form
    qualifiers, not part of the searchable brand/drug name."""
    return re.sub(r"\s*\([^)]*\)\s*", " ", name).strip()


def verify_row(row: dict, checkpoint: dict, logger) -> dict:
    docket_id = row["docket_id"]
    out = {k: row.get(k, "") for k in OUT_FIELDNAMES if k in row}
    out["piv_row_id"] = row["piv_row_id"]
    out["drug_name"] = row["drug_name"]
    out["rld_name"] = row["rld_name"]
    out["nda_number"] = row["nda_number"]
    out["company"] = row["company"]
    out["confidence"] = row["confidence"]
    out["docket_id"] = docket_id
    out["case_name"] = row["case_name"]
    out["drug_name_matched"] = False
    out["brand_name_matched"] = False
    out["nda_number_cited_in_complaint"] = False
    out["anda_numbers_found"] = ""
    out["other_nda_numbers_found"] = ""
    out["complaint_text_path"] = ""

    entry = checkpoint.get(docket_id)
    if entry is None:
        out["verification_status"] = "NOT_FETCHED"
        return out

    has_text = entry.get("has_plain_text") in (True, "True")
    if not has_text:
        out["verification_status"] = "NO_FREE_TEXT"
        return out

    text_path = Path(entry.get("complaint_text_path", ""))
    if not text_path.exists():
        logger.warning(
            "Docket %s: checkpoint says has_plain_text but %s is missing",
            docket_id, text_path,
        )
        out["verification_status"] = "NO_FREE_TEXT"
        return out

    out["complaint_text_path"] = str(text_path)
    text = text_path.read_text(encoding="utf-8")

    drug_name = strip_parenthetical(row["drug_name"])
    brand_name = strip_parenthetical(row["rld_name"])
    out["drug_name_matched"] = bool(drug_name) and drug_name.lower() in text.lower()
    out["brand_name_matched"] = bool(brand_name) and brand_name.lower() in text.lower()

    anda_numbers = sorted(set(ANDA_RE.findall(text)))
    nda_numbers = sorted(set(NDA_RE.findall(text)))
    out["anda_numbers_found"] = ";".join(anda_numbers)
    out["nda_number_cited_in_complaint"] = row["nda_number"] in nda_numbers
    out["other_nda_numbers_found"] = ";".join(n for n in nda_numbers if n != row["nda_number"])

    # A bare ingredient-name match is NOT sufficient on its own: the same
    # ingredient can appear in an unrelated combination product's complaint
    # (confirmed case: Tazarotene/Arazlo matched docket 63888425 on the word
    # "Tazarotene" alone, but that complaint is entirely about Duobrii, a
    # different halobetasol propionate/tazarotene combination product --
    # see docs/decision_log.md, 2026-11-29). Require the brand/RLD name or
    # the PIV row's own NDA number -- either is specific enough to identify
    # the actual product in suit; drug_name_matched is still recorded above
    # as supporting evidence, just never sufficient by itself.
    if out["brand_name_matched"] or out["nda_number_cited_in_complaint"]:
        out["verification_status"] = "DRUG_VERIFIED"
    else:
        out["verification_status"] = "NOT_CONFIRMED"

    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    links_path = DATA_FINAL / "ftf_links.csv"
    if not links_path.exists():
        logger.error("%s not found -- run 10_build_ftf_links.py first", links_path)
        return 1

    checkpoint_path = DATA_INTERIM / f"complaint_fetch_checkpoint_{company_slug}.json"
    checkpoint = load_json(checkpoint_path, {})
    if not checkpoint:
        logger.error(
            "%s not found or empty -- run 06_fetch_complaint_text.py first", checkpoint_path,
        )
        return 1

    with open(links_path, newline="", encoding="utf-8") as f:
        all_links = list(csv.DictReader(f))
    links = [r for r in all_links if r["company"] == args.company]
    logger.info("Loaded %d ftf_links.csv rows for %s (of %d total)", len(links), args.company, len(all_links))

    results = [verify_row(row, checkpoint, logger) for row in links]

    out_path = DATA_FINAL / f"ftf_links_verified_{company_slug}.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=OUT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(results)
    tmp_path.replace(out_path)

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verification_status"]] = counts.get(r["verification_status"], 0) + 1

    report_lines = [
        f"# Complaint-text verification -- {args.company} pilot",
        "",
        f"Checked {len(results)} ftf_links.csv rows against complaint text fetched by "
        "06_fetch_complaint_text.py. This is independent corroboration of drug identity "
        "(PIV row's drug/brand name found in the actual complaint, or the PIV row's NDA "
        "number cited in it) -- it does not change any row's confidence tier. Status here "
        "is DRUG_VERIFIED, not CONFIRMED: this proves drug identity, not first-filer "
        "status; see docs/decision_log.md for how CONFIRMED is assigned.",
        "",
        "## Status counts",
        "",
    ]
    for status, count in sorted(counts.items(), key=lambda kv: -kv[1]):
        report_lines.append(f"- {status}: {count}")

    not_confirmed = [r for r in results if r["verification_status"] == "NOT_CONFIRMED"]
    if not_confirmed:
        report_lines += [
            "",
            "## NOT_CONFIRMED rows (complaint text available, but neither the drug name, "
            "brand name, nor NDA number was found in it -- worth a manual look; this may "
            "mean the 09/10 timing-based match picked the wrong case, or just that the "
            "complaint phrases the drug differently than FDA's PIV list)",
            "",
        ]
        for r in not_confirmed:
            report_lines.append(
                f"- `{r['piv_row_id']}` -> docket {r['docket_id']} ({r['case_name']}), "
                f"confidence={r['confidence']}"
            )

    not_fetched = [r for r in results if r["verification_status"] in ("NOT_FETCHED", "NO_FREE_TEXT")]
    if not_fetched:
        report_lines += [
            "",
            f"## No verification possible ({len(not_fetched)} rows)",
            "",
            "Either the docket wasn't in the complaint-fetch checkpoint yet (fetch still "
            "running or not yet covering this docket), or RECAP has no free plain text for "
            "it (would require a paid PACER pull, which 06_fetch_complaint_text.py "
            "deliberately does not do).",
        ]

    report_path = OUTPUTS / f"link_verification_report_{company_slug}.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    logger.info(
        "%s complete: %s written to %s; report at %s",
        STAGE, dict(counts), out_path, report_path,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
