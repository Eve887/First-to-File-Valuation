"""
Phase 3, stage 1: generate CANDIDATE matches between FDA Paragraph IV list
rows and a company's CourtListener ANDA-patent cases, by (a) resolving each
PIV row's NDA number to its brand holder via Orange Book, (b) checking
whether that holder's name overlaps with the court case's plaintiff-side
name, (c) checking the case was filed in a plausible window after the PIV
row's date of submission, AND (d) requiring independent drug-identity
evidence — see "Drug-identity gate" below. (d) was added 2026-11-28 after
complaint-text verification (11/12) proved that (a)+(b)+(c) alone produces
false matches: when one plaintiff sues the target company over several
different drugs with filing dates that happen to land in the same gap
window, (a)-(c) can't tell those suits apart and fans one real lawsuit out
across every one of that plaintiff's PIV rows in the window (confirmed
concretely — see docs/decision_log.md's 2026-11-28 entry, e.g. a Merck
complaint entirely about DIFICID/fidaxomicin wrongly linked to unrelated
Letermovir and Vericiguat PIV rows).

Drug-identity gate: a (PIV row, case) pair is only kept as a candidate if
at least one of these is true, each checked independently and recorded in
`identity_evidence_types` (pipe-joined) / `identity_evidence_detail`:
  - "complaint_text": the PIV row's drug name or brand (RLD) name appears
    in the docket's free RECAP complaint plain text
    (06_fetch_complaint_text.py's output).
  - "entry_description": the drug/brand name appears in the docket entry's
    own clerk-written description/title (available even when the full
    complaint text isn't, since it comes from the docket-entry fetch
    itself, not a RECAP document purchase).
  - "orange_book_patent": one of the Orange-Book-listed patent numbers for
    the PIV row's NDA is cited (as "Patent No./Nos. ...") anywhere in the
    available text (complaint text and/or entry description).
A pair with none of these is dropped entirely, not just downgraded — this
is a CANDIDATE generator, not a final linking decision, but an evidenced
one: it narrows ~1650 PIV rows x ~150 cases down to a short list for hand
review (Confirmed/Probable/Possible/Not), which is the actual Phase 3
deliverable (docs/decision_log.md).

This script now requires `06_fetch_complaint_text.py`'s output
(`data/final/courtlistener_complaints_<company>.csv`) as a prerequisite,
since the identity gate depends on it.

Usage:
    python src/09_match_piv_to_cases.py --company "Sun Pharma" [--max-gap-days 730]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import datetime
from pathlib import Path

from common import DATA_FINAL, setup_logging

COMPANY_ALIASES_PATH = Path(__file__).resolve().parent.parent / "company_aliases.csv"

STAGE = "09_match_piv_to_cases"

CORPORATE_STOPWORDS = {
    "INC", "INCORPORATED", "LLC", "LTD", "LIMITED", "CORP", "CORPORATION",
    "CO", "COMPANY", "PLC", "GMBH", "AG", "NV", "SA", "CV", "BV", "LP",
    "LLP", "PHARMACEUTICAL", "PHARMACEUTICALS", "PHARMA", "GROUP",
    "HOLDINGS", "INTERNATIONAL", "USA", "US", "AMERICA", "AND", "THE",
    "UNLIMITED", "LABORATORIES", "LABS", "GLOBAL", "DIV", "SUB", "OF",
    "INDUSTRIES", "CHEMICAL", "CHEMICALS", "HEALTH",
}
# "HEALTH" confirmed causing a false match in the Sun Pharma pilot: "RADIUS
# HEALTH INC" (Abaloparatide's real applicant) and "PH HEALTH LTD"
# (Vasopressin's) both token-overlapped the unrelated plaintiff "BAUSCH
# HEALTH IRELAND LIMITED" on this single generic word — see
# docs/decision_log.md, 2026-11-28 entry, for the complaint-text proof.


def normalize_company(name: str) -> list[str]:
    if not name:
        return []
    name = name.upper().replace("&", " AND ")
    name = re.sub(r"[^\w\s]", " ", name)
    tokens = [t for t in name.split() if t not in CORPORATE_STOPWORDS and len(t) > 2]
    return tokens


def company_overlap(tokens_a: list[str], tokens_b: list[str]) -> list[str]:
    return sorted(set(tokens_a) & set(tokens_b))


def parse_iso_date(s: str):
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


def strip_parenthetical(name: str) -> str:
    """'Zepbound (Autoinjector)' -> 'Zepbound' -- matches
    11_verify_links_with_complaints.py's treatment of the same field."""
    return re.sub(r"\s*\([^)]*\)\s*", " ", name).strip()


PATENT_LIST_RE = re.compile(r"Patents?\s+No\.?s?\.?\s*((?:[\d,]+(?:\s*(?:,|and)\s*)?)+)", re.IGNORECASE)
PATENT_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3}){1,3}")


def extract_cited_patent_numbers(text: str) -> set[str]:
    """Best-effort regex, not authoritative on its own (same caveat as the
    ANDA/NDA extraction in 11_verify_links_with_complaints.py) -- looks for
    comma-grouped numbers following 'Patent No./Nos.', e.g. 'Patent Nos.
    8,551,957 and 8,163,780'."""
    found = set()
    for m in PATENT_LIST_RE.finditer(text):
        for num in PATENT_NUMBER_RE.findall(m.group(1)):
            found.add(num.replace(",", ""))
    return found


def load_complaint_evidence(company_slug: str, logger) -> dict[str, dict]:
    """Loads 06_fetch_complaint_text.py's output, returning
    docket_id -> {"entry_description": str, "complaint_text": str}.
    complaint_text is "" when no free RECAP text was available (would
    require a paid PACER pull, which this pipeline does not perform)."""
    complaints_path = DATA_FINAL / f"courtlistener_complaints_{company_slug}.csv"
    if not complaints_path.exists():
        logger.error(
            "%s not found -- run 06_fetch_complaint_text.py first "
            "(required for the drug-identity evidence gate)", complaints_path,
        )
        return None  # type: ignore[return-value]

    evidence: dict[str, dict] = {}
    with open(complaints_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            docket_id = row["docket_id"]
            complaint_text = ""
            if row.get("has_plain_text") in ("True", "true", "1") and row.get("complaint_text_path"):
                text_path = Path(row["complaint_text_path"])
                if text_path.exists():
                    complaint_text = text_path.read_text(encoding="utf-8")
                else:
                    logger.warning(
                        "Docket %s: complaint_text_path %s missing on disk", docket_id, text_path,
                    )
            evidence[docket_id] = {
                "entry_description": row.get("entry_description", ""),
                "complaint_text": complaint_text,
            }
    return evidence


def find_identity_evidence(drug_name: str, rld_name: str, patent_numbers: set[str], evidence: dict) -> tuple[list[str], str]:
    """Checks the three evidence sources independently; returns
    (evidence_types, human-readable detail). Empty list means no evidence --
    the caller drops the candidate entirely."""
    drug = strip_parenthetical(drug_name).lower()
    brand = strip_parenthetical(rld_name).lower()
    types: list[str] = []
    details: list[str] = []

    entry_desc = evidence.get("entry_description", "") or ""
    complaint_text = evidence.get("complaint_text", "") or ""

    if complaint_text:
        hit = None
        if drug and drug in complaint_text.lower():
            hit = drug_name
        elif brand and brand in complaint_text.lower():
            hit = rld_name
        if hit:
            types.append("complaint_text")
            details.append(f"'{hit}' found in complaint text")

    if entry_desc:
        hit = None
        if drug and drug in entry_desc.lower():
            hit = drug_name
        elif brand and brand in entry_desc.lower():
            hit = rld_name
        if hit:
            types.append("entry_description")
            details.append(f"'{hit}' found in docket entry description")

    if patent_numbers:
        cited = extract_cited_patent_numbers(complaint_text) | extract_cited_patent_numbers(entry_desc)
        matched_patents = sorted(cited & patent_numbers)
        if matched_patents:
            types.append("orange_book_patent")
            details.append(f"Orange Book patent(s) {','.join(matched_patents)} cited in case text")

    return types, "; ".join(details)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    parser.add_argument("--max-gap-days", type=int, default=730, help="Max days between PIV submission and case filing")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    piv_path = DATA_FINAL / "piv_list.csv"
    ob_path = DATA_FINAL / "orange_book_products.csv"
    ob_patents_path = DATA_FINAL / "orange_book_patents.csv"
    cases_path = DATA_FINAL / f"courtlistener_cases_{company_slug}.csv"

    for p in (piv_path, ob_path, ob_patents_path, cases_path):
        if not p.exists():
            logger.error("%s not found — run the prerequisite stage first", p)
            return 1

    complaint_evidence = load_complaint_evidence(company_slug, logger)
    if complaint_evidence is None:
        return 1

    with open(COMPANY_ALIASES_PATH, newline="", encoding="utf-8") as f:
        alias_rows = list(csv.DictReader(f))
    target_company_tokens: set[str] = set()
    for r in alias_rows:
        if r["canonical_company"] == args.company:
            target_company_tokens |= set(normalize_company(r["alias"]))
    logger.info("Target company (%s) own-name tokens (for self-match exclusion): %s", args.company, sorted(target_company_tokens))

    with open(piv_path, newline="", encoding="utf-8") as f:
        piv_rows = list(csv.DictReader(f))
    with open(ob_path, newline="", encoding="utf-8") as f:
        ob_rows = list(csv.DictReader(f))
    with open(cases_path, newline="", encoding="utf-8") as f:
        case_rows = list(csv.DictReader(f))

    logger.info("Loaded %d PIV rows, %d Orange Book product rows, %d %s cases", len(piv_rows), len(ob_rows), len(case_rows), args.company)

    nda_to_applicant: dict[str, str] = {}
    for r in ob_rows:
        if r["Appl_Type"] == "N":
            nda_to_applicant[r["appl_no_normalized"]] = r["Applicant_Full_Name"]
    logger.info("Built NDA -> Applicant map for %d NDAs", len(nda_to_applicant))

    with open(ob_patents_path, newline="", encoding="utf-8") as f:
        ob_patent_rows = list(csv.DictReader(f))
    nda_to_patents: dict[str, set[str]] = {}
    for r in ob_patent_rows:
        if r["Appl_Type"] != "N" or not r.get("Patent_No"):
            continue
        m = re.match(r"\d+", r["Patent_No"])
        if not m:
            continue
        nda_to_patents.setdefault(r["appl_no_normalized"], set()).add(m.group(0))
    logger.info("Built NDA -> Patent-number map for %d NDAs", len(nda_to_patents))

    for c in case_rows:
        c["_tokens"] = normalize_company(c.get("case_name_plaintiff_side", ""))
        c["_date_filed"] = parse_iso_date(c.get("date_filed", ""))

    unresolved_nda = 0
    no_applicant_tokens = 0
    no_identity_evidence = 0
    candidates = []

    for piv in piv_rows:
        if piv.get("pre_mma") == "True":
            continue
        nda = piv.get("nda_number")
        if not nda:
            continue
        applicant = nda_to_applicant.get(nda)
        if not applicant:
            unresolved_nda += 1
            continue
        applicant_tokens = normalize_company(applicant)
        if not applicant_tokens:
            no_applicant_tokens += 1
            continue
        if set(applicant_tokens) & target_company_tokens:
            # This PIV row's NDA is held by the target company itself (e.g. Sun
            # Pharma owns this brand) — irrelevant to "did this company challenge
            # someone else's patent", regardless of which side of any related
            # lawsuit it's on. Not a candidate for this company's FTF linking.
            continue

        submission_date = parse_iso_date(piv.get("date_of_submission", ""))
        if not submission_date:
            continue

        patent_numbers = nda_to_patents.get(nda, set())

        for case in case_rows:
            overlap = company_overlap(applicant_tokens, case["_tokens"])
            if not overlap:
                continue
            filed = case["_date_filed"]
            if not filed:
                continue
            gap_days = (filed - submission_date).days
            if gap_days < 0 or gap_days > args.max_gap_days:
                continue

            docket_evidence = complaint_evidence.get(case["docket_id"], {})
            evidence_types, evidence_detail = find_identity_evidence(
                piv["drug_name"], piv["rld_name"], patent_numbers, docket_evidence,
            )
            if not evidence_types:
                no_identity_evidence += 1
                continue

            candidates.append({
                "piv_row_id": piv["row_id"],
                "drug_name": piv["drug_name"],
                "rld_name": piv["rld_name"],
                "nda_number": nda,
                "applicant_full_name": applicant,
                "date_of_submission": piv["date_of_submission"],
                "num_andas_submitted": piv["num_andas_submitted"],
                "status_tags": piv["status_tags"],
                "docket_id": case["docket_id"],
                "case_name": case["case_name"],
                "court_citation_string": case["court_citation_string"],
                "date_filed": case["date_filed"],
                "gap_days": gap_days,
                "company_match_tokens": "|".join(overlap),
                "matched_aliases": case["matched_aliases"],
                "identity_evidence_types": "|".join(evidence_types),
                "identity_evidence_detail": evidence_detail,
            })

    logger.info(
        "Candidate generation done: %d candidates, %d PIV rows with no Orange Book NDA match, "
        "%d applicants with no usable name tokens, %d pairs dropped for lacking drug-identity evidence",
        len(candidates), unresolved_nda, no_applicant_tokens, no_identity_evidence,
    )

    candidates.sort(key=lambda c: (c["piv_row_id"], c["gap_days"]))

    out_path = DATA_FINAL / f"phase3_candidate_matches_{company_slug}.csv"
    fieldnames = [
        "piv_row_id", "drug_name", "rld_name", "nda_number", "applicant_full_name",
        "date_of_submission", "num_andas_submitted", "status_tags",
        "docket_id", "case_name", "court_citation_string", "date_filed", "gap_days",
        "company_match_tokens", "matched_aliases",
        "identity_evidence_types", "identity_evidence_detail",
    ]
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(candidates)
    tmp_path.replace(out_path)

    distinct_drugs = len(set(c["piv_row_id"] for c in candidates))
    logger.info(
        "%s complete: %d candidate (PIV row, case) pairs covering %d distinct PIV rows, written to %s",
        STAGE, len(candidates), distinct_drugs, out_path,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
