"""
Phase 5 prerequisite: classify each of this company's TERMINATED CourtListener
ANDA-patent dockets (nature of suit 835) as SETTLED / WON (generic/Sun
prevailed) / LOST (brand prevailed) / UNKNOWN, by reading the docket's own
most-recent entries (not a web-search summary) -- this is the real-data
input `18_valuation.py` needs for "probability of success by litigation
status," per instruction ("use the base rate from our own Phase 2 case
outcomes (count won/lost/settled)").

Method: for each terminated docket, fetch its docket entries from
CourtListener ordered by date_filed descending (the termination order --
"SO ORDERED... Civil Case Terminated", a stipulated dismissal, a judgment,
etc. -- is always among the last few entries), and classify from keyword
matches in those entries' own clerk-written descriptions. A docket whose
last entries don't match any recognized pattern is recorded UNKNOWN rather
than guessed -- absence of a clear signal is not forced into a category
(rules/data-quality.md "Never Hide Uncertainty").

This is NOT a legal-outcome classifier with case-law-level precision -- it
reads the same entry descriptions a human would skim on PACER/RECAP, using
the common standardized phrasings ANDA patent litigation actually produces.
Ambiguous or terse entries are left UNKNOWN; see
docs/decision_log.md for the full method and a dump of what was found.

This script is NOT the valuation model -- it produces one input file
(`data/final/case_outcomes_<company_slug>.csv`) that `18_valuation.py`
reads to compute the OPEN-case base-rate probability of success.

Usage:
    python src/case_outcomes.py --company "Sun Pharma" [--dry-run] [--force]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time

from common import (
    DATA_FINAL,
    DATA_INTERIM,
    atomic_write_json,
    fetch_with_retries,
    get_courtlistener_token,
    load_json,
    make_session,
    setup_logging,
)

STAGE = "case_outcomes"
DOCKET_ENTRIES_URL = "https://www.courtlistener.com/api/rest/v4/docket-entries/"
POLITE_DELAY_SECONDS = 13.0

FIELDNAMES = [
    "docket_id", "case_name", "date_filed", "date_terminated",
    "classification", "classification_basis", "sample_entries_text",
]

# Checked in order -- first match wins. Patterns are deliberately specific
# (standard clerk phrasings in federal ANDA patent litigation dockets), not
# single ambiguous words.
SETTLED_PATTERNS = [
    r"stipulation of dismissal", r"stipulated dismissal",
    r"consent (order|judgment) of dismissal", r"joint stipulation.*dismiss",
    r"notice of settlement", r"settlement agreement",
    r"consent (judgment|order).{0,100}dismiss",  # e.g. "CONSENT JUDGMENT AND ORDER that all ... are hereby dismissed"
    r"voluntarily dismiss", r"notice of voluntary dismissal",
    r"joint motion.{0,60}dismiss", r"stipulated final judgment",
]
# A member case in a consolidated/MDL-style docket often shows only an
# administrative "CASE CLOSED (see lead case ...)" entry, or an MDL
# transfer/remand order -- the real disposition is recorded on the LEAD
# case's own docket, not fetched here. Tagged distinctly (not silently
# folded into UNKNOWN or guessed as SETTLED) so the gap is visible, per
# rules/data-quality.md.
LEAD_CASE_PATTERN = r"case closed.{0,40}(see|per).{0,80}(lead case|c\.a\. no)"
MDL_TRANSFER_PATTERN = r"(conditional (remand|transfer) order|suggestion of remand|mdl no\.)"

JUDGMENT_CLAUSE_RE = re.compile(r"judgment[^.]{0,200}")


def _directional_judgment_outcome(clause: str) -> str | None:
    """Looks for 'against X' / 'in favor of X' near the word 'judgment' and
    returns LOST (brand/plaintiff prevails) or WON (generic/defendant
    prevails) based on which party is named -- checking 'against' first
    since it is the less ambiguous phrasing. Returns None if neither party
    is named clearly (e.g. a motion ABOUT a judgment, not the ruling itself)."""
    against_defendant = re.search(r"against[^.]{0,30}\bdefendant", clause)
    against_plaintiff = re.search(r"against[^.]{0,30}\bplaintiff", clause)
    favor_defendant = re.search(r"in favor of[^.]{0,15}\bdefendant", clause)
    favor_plaintiff = re.search(r"in favor of[^.]{0,15}\bplaintiff", clause)
    if against_defendant:
        return "LOST"
    if against_plaintiff:
        return "WON"
    if favor_plaintiff:
        return "LOST"
    if favor_defendant:
        return "WON"
    return None


def classify(text: str) -> tuple[str, str]:
    lower = text.lower()
    for pat in SETTLED_PATTERNS:
        if re.search(pat, lower):
            return "SETTLED", f"matched /{pat}/"

    for m in JUDGMENT_CLAUSE_RE.finditer(lower):
        outcome = _directional_judgment_outcome(m.group(0))
        if outcome:
            return outcome, f"directional judgment clause: {m.group(0)[:100]!r}"

    if re.search(r"permanent injunction", lower):
        return "LOST", "permanent injunction (blocks the ANDA filer)"

    if re.search(MDL_TRANSFER_PATTERN, lower):
        return "UNKNOWN_MDL_TRANSFER", "sampled entries are an MDL transfer/remand order, not a final disposition"
    if re.search(LEAD_CASE_PATTERN, lower):
        return "UNKNOWN_LEAD_CASE", "disposition recorded on a separate lead-case docket, not fetched"
    return "UNKNOWN", "no recognized pattern in sampled entries"


def fetch_recent_entries(session, docket_id: str, logger) -> list[dict]:
    url = f"{DOCKET_ENTRIES_URL}?docket={docket_id}&order_by=-date_filed&format=json"
    resp = fetch_with_retries(session, url, logger)
    data = resp.json()
    return data.get("results", [])[:6]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--reclassify-only", action="store_true",
        help="Re-run classify() against the cached checkpoint's sample_entries_text only -- "
             "no new API calls. Use after improving the regex patterns.",
    )
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    company_slug = args.company.lower().replace(" ", "_").replace("'", "")

    cases_path = DATA_FINAL / f"courtlistener_cases_{company_slug}.csv"
    if not cases_path.exists():
        logger.error("%s not found", cases_path)
        return 1

    with open(cases_path, newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    terminated = [c for c in cases if c.get("date_terminated")]
    open_cases = [c for c in cases if not c.get("date_terminated")]
    logger.info(
        "Loaded %d cases for %s (%d terminated, %d open)",
        len(cases), args.company, len(terminated), len(open_cases),
    )

    if args.dry_run:
        logger.info("[dry-run] would classify %d terminated dockets", len(terminated))
        return 0

    checkpoint_path = DATA_INTERIM / f"case_outcomes_checkpoint_{company_slug}.json"

    if args.reclassify_only:
        checkpoint = load_json(checkpoint_path, {})
        records = []
        for case in terminated:
            docket_id = case["docket_id"]
            cached = checkpoint.get(docket_id)
            if cached is None:
                records.append({
                    "docket_id": docket_id, "case_name": case["case_name"],
                    "date_filed": case["date_filed"], "date_terminated": case["date_terminated"],
                    "classification": "NOT_FETCHED_YET", "classification_basis": "not in checkpoint",
                    "sample_entries_text": "",
                })
                continue
            classification, basis = classify(cached.get("sample_entries_text", ""))
            records.append({
                "docket_id": docket_id, "case_name": case["case_name"],
                "date_filed": case["date_filed"], "date_terminated": case["date_terminated"],
                "classification": classification, "classification_basis": basis,
                "sample_entries_text": cached.get("sample_entries_text", ""),
            })
        for case in open_cases:
            records.append({
                "docket_id": case["docket_id"], "case_name": case["case_name"],
                "date_filed": case["date_filed"], "date_terminated": "",
                "classification": "OPEN", "classification_basis": "date_terminated is blank",
                "sample_entries_text": "",
            })
        out_path = DATA_FINAL / f"case_outcomes_{company_slug}.csv"
        tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
        with open(tmp_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            for r in records:
                writer.writerow({k: r.get(k, "") for k in FIELDNAMES})
        tmp_path.replace(out_path)
        from collections import Counter
        counts = Counter(r["classification"] for r in records)
        logger.info("%s (reclassify-only) complete: %s written to %s", STAGE, dict(counts), out_path)
        return 0

    token = get_courtlistener_token()
    if not token:
        logger.error("No CourtListener API token found")
        return 1

    session = make_session()
    session.headers.update({"Authorization": f"Token {token}"})

    checkpoint_path = DATA_INTERIM / f"case_outcomes_checkpoint_{company_slug}.json"
    checkpoint = load_json(checkpoint_path, {})

    records = []
    for i, case in enumerate(terminated):
        docket_id = case["docket_id"]
        if not args.force and docket_id in checkpoint:
            records.append(checkpoint[docket_id])
            continue

        try:
            entries = fetch_recent_entries(session, docket_id, logger)
        except Exception as exc:  # noqa: BLE001
            logger.error("Docket %s: failed: %s", docket_id, exc)
            record = {
                "docket_id": docket_id, "case_name": case["case_name"],
                "date_filed": case["date_filed"], "date_terminated": case["date_terminated"],
                "classification": "UNKNOWN", "classification_basis": f"fetch failed: {exc}",
                "sample_entries_text": "",
            }
            records.append(record)
            checkpoint[docket_id] = record
            atomic_write_json(checkpoint_path, checkpoint)
            if i < len(terminated) - 1:
                time.sleep(POLITE_DELAY_SECONDS)
            continue

        combined_text = " || ".join(e.get("description", "") or "" for e in entries)
        classification, basis = classify(combined_text)

        record = {
            "docket_id": docket_id, "case_name": case["case_name"],
            "date_filed": case["date_filed"], "date_terminated": case["date_terminated"],
            "classification": classification, "classification_basis": basis,
            "sample_entries_text": combined_text[:2000],
        }
        records.append(record)
        checkpoint[docket_id] = record
        atomic_write_json(checkpoint_path, checkpoint)

        logger.info(
            "[%d/%d] docket %s (%s): %s (%s)",
            i + 1, len(terminated), docket_id, case["case_name"][:50], classification, basis,
        )

        if i < len(terminated) - 1:
            time.sleep(POLITE_DELAY_SECONDS)

    # Open cases get their own rows, classification=OPEN, no API call needed.
    for case in open_cases:
        records.append({
            "docket_id": case["docket_id"], "case_name": case["case_name"],
            "date_filed": case["date_filed"], "date_terminated": "",
            "classification": "OPEN", "classification_basis": "date_terminated is blank",
            "sample_entries_text": "",
        })

    out_path = DATA_FINAL / f"case_outcomes_{company_slug}.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for r in records:
            writer.writerow({k: r.get(k, "") for k in FIELDNAMES})
    tmp_path.replace(out_path)

    from collections import Counter
    counts = Counter(r["classification"] for r in records)
    logger.info("%s complete: %s written to %s", STAGE, dict(counts), out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
