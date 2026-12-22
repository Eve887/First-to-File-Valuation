"""
Phase 2, stage 1: collect ANDA patent-litigation dockets from CourtListener
for one company's known legal-name aliases (company_aliases.csv), so Phase 3
can match them against FDA Paragraph IV list rows by timing and drug name.

Requires a CourtListener API token — see common.get_courtlistener_token()
for how it's located (COURTLISTENER_API_TOKEN env var, or a local gitignored
.secrets/courtlistener_token.txt file). Never paste the token into chat.

Usage:
    python src/05_fetch_courtlistener_cases.py --company "Sun Pharma" [--dry-run] [--force]

Exit codes:
    0 - at least one alias fetched successfully
    1 - token missing, or every alias failed
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path
from typing import Optional

from common import (
    DATA_FINAL,
    DATA_INTERIM,
    atomic_write_json,
    fetch_with_retries,
    get_courtlistener_token,
    load_json,
    make_session,
    setup_logging,
    utc_now_iso,
)

STAGE = "05_fetch_courtlistener_cases"

SEARCH_URL = "https://www.courtlistener.com/api/rest/v4/search/"
NATURE_OF_SUIT_ANDA = "835"
POLITE_DELAY_SECONDS = 13.0  # observed real limit is ~5/min; this avoids 429s rather than relying on retry-backoff

COMPANY_ALIASES_PATH = Path(__file__).resolve().parent.parent / "company_aliases.csv"

FIELDNAMES = [
    "company", "docket_id", "case_name", "case_name_plaintiff_side", "case_name_defendant_side",
    "court_id", "court_citation_string", "date_filed", "date_terminated", "docket_number",
    "absolute_url", "pacer_case_id", "cause", "nature_of_suit", "assigned_to", "parties",
    "matched_aliases", "retrieved_at_utc",
]


def load_aliases(company: str, logger) -> list[str]:
    with open(COMPANY_ALIASES_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    aliases = [r["alias"] for r in rows if r["canonical_company"] == company]
    if not aliases:
        logger.error("No aliases found for company %r in %s", company, COMPANY_ALIASES_PATH)
    else:
        logger.info("Loaded %d aliases for %s: %s", len(aliases), company, aliases)
    return aliases


def extract_fields(result: dict) -> dict:
    """Maps one raw CourtListener v4 search result (type=d) into our schema.
    Isolated here because the exact field names were not verifiable without
    a live API token at the time this was written — adjust this function
    after inspecting one real response (see the --dry-run / first-run log,
    which prints the raw keys of the first result)."""
    case_name = result.get("caseName") or result.get("case_name") or ""
    plaintiff_side, defendant_side = "", ""
    if " v. " in case_name:
        plaintiff_side, defendant_side = case_name.split(" v. ", 1)
    elif " v " in case_name:
        plaintiff_side, defendant_side = case_name.split(" v ", 1)

    parties = result.get("party") or result.get("parties") or []
    if isinstance(parties, list):
        parties_str = "|".join(str(p) for p in parties)
    else:
        parties_str = str(parties) if parties else ""

    return {
        "docket_id": result.get("docket_id") or result.get("id"),
        "case_name": case_name,
        "case_name_plaintiff_side": plaintiff_side.strip(),
        "case_name_defendant_side": defendant_side.strip(),
        "court_id": result.get("court_id") or result.get("court"),
        "court_citation_string": result.get("court_citation_string") or "",
        "date_filed": result.get("dateFiled") or result.get("date_filed") or "",
        "date_terminated": result.get("dateTerminated") or result.get("date_terminated") or "",
        "docket_number": result.get("docketNumber") or result.get("docket_number") or "",
        "absolute_url": result.get("docket_absolute_url") or result.get("absolute_url") or "",
        "pacer_case_id": result.get("pacer_case_id") or "",
        "cause": result.get("cause") or "",
        "nature_of_suit": result.get("suitNature") or result.get("nature_of_suit") or "",
        "assigned_to": result.get("assignedTo") or result.get("assigned_to_str") or "",
        "parties": parties_str,
    }


def fetch_alias(session, alias: str, logger) -> list[dict]:
    params = {
        "type": "d",
        "party_name": alias,
        "nature_of_suit": NATURE_OF_SUIT_ANDA,
        "order_by": "dateFiled asc",
        "format": "json",
    }
    url = SEARCH_URL + "?" + "&".join(f"{k}={requests_quote(v)}" for k, v in params.items())

    results = []
    page_count = 0
    first_result_logged = False
    while url:
        resp = fetch_with_retries(session, url, logger)
        data = resp.json()

        if not first_result_logged and data.get("results"):
            logger.info("First raw result keys for alias %r: %s", alias, sorted(data["results"][0].keys()))
            first_result_logged = True

        page_results = data.get("results", [])
        results.extend(page_results)
        page_count += 1
        logger.info(
            "Alias %r: page %d, %d results this page (%d total so far, count=%s)",
            alias, page_count, len(page_results), len(results), data.get("count"),
        )

        url = data.get("next")
        if url:
            time.sleep(POLITE_DELAY_SECONDS)

    return results


def requests_quote(value: str) -> str:
    from urllib.parse import quote
    return quote(str(value), safe="")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", type=str, default="Sun Pharma", help="Canonical company name as in company_aliases.csv")
    parser.add_argument("--dry-run", action="store_true", help="Print planned alias queries without fetching")
    parser.add_argument("--force", action="store_true", help="Re-fetch aliases already marked done in the checkpoint")
    args = parser.parse_args()

    logger = setup_logging(STAGE)

    token = get_courtlistener_token()
    if not token and not args.dry_run:
        logger.error(
            "No CourtListener API token found. Set COURTLISTENER_API_TOKEN as an "
            "environment variable, or put it in %s (gitignored). Never paste it into chat.",
            Path(__file__).resolve().parent.parent / ".secrets" / "courtlistener_token.txt",
        )
        return 1

    aliases = load_aliases(args.company, logger)
    if not aliases:
        return 1

    company_slug = args.company.lower().replace(" ", "_").replace("'", "")
    checkpoint_path = DATA_INTERIM / f"courtlistener_checkpoint_{company_slug}.json"
    DATA_INTERIM.mkdir(parents=True, exist_ok=True)
    checkpoint = load_json(checkpoint_path, {})

    if args.dry_run:
        for alias in aliases:
            logger.info("[dry-run] would query CourtListener for party_name=%r, nature_of_suit=835", alias)
        return 0

    session = make_session()
    session.headers.update({"Authorization": f"Token {token}"})

    cases_by_docket_id: dict[int, dict] = {}
    succeeded, failed = [], []

    for alias in aliases:
        if not args.force and checkpoint.get(alias, {}).get("status") == "done":
            logger.info("Alias %r already fetched (checkpoint) — skipping", alias)
            succeeded.append(alias)
            for docket_id, record in checkpoint[alias].get("cases", {}).items():
                existing = cases_by_docket_id.setdefault(int(docket_id), record)
                matched = set(existing.get("matched_aliases", "").split("|")) | {alias}
                existing["matched_aliases"] = "|".join(sorted(m for m in matched if m))
            continue

        try:
            raw_results = fetch_alias(session, alias, logger)
        except Exception as exc:  # noqa: BLE001
            logger.error("Alias %r: failed: %s", alias, exc)
            failed.append(alias)
            checkpoint[alias] = {"status": "failed", "reason": str(exc)}
            atomic_write_json(checkpoint_path, checkpoint)
            continue

        retrieved_at = utc_now_iso()
        alias_cases = {}
        for raw in raw_results:
            fields = extract_fields(raw)
            docket_id = fields["docket_id"]
            if docket_id is None:
                logger.warning("Alias %r: result with no docket_id, skipping: %r", alias, raw)
                continue
            fields["company"] = args.company
            fields["retrieved_at_utc"] = retrieved_at
            fields["matched_aliases"] = alias
            alias_cases[str(docket_id)] = fields

            existing = cases_by_docket_id.get(docket_id)
            if existing:
                matched = set(existing.get("matched_aliases", "").split("|")) | {alias}
                existing["matched_aliases"] = "|".join(sorted(m for m in matched if m))
            else:
                cases_by_docket_id[docket_id] = fields

        checkpoint[alias] = {"status": "done", "count": len(alias_cases), "cases": alias_cases}
        atomic_write_json(checkpoint_path, checkpoint)
        succeeded.append(alias)
        logger.info("Alias %r: done, %d unique cases", alias, len(alias_cases))

    logger.info("Succeeded aliases: %s", succeeded)
    if failed:
        logger.warning("Failed aliases: %s", failed)

    if not succeeded:
        logger.error("All aliases failed — blocking failure")
        return 1

    out_path = DATA_FINAL / f"courtlistener_cases_{company_slug}.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for record in sorted(cases_by_docket_id.values(), key=lambda r: r.get("date_filed") or ""):
            writer.writerow({k: record.get(k, "") for k in FIELDNAMES})
    tmp_path.replace(out_path)

    logger.info("%s complete: %d unique cases written to %s", STAGE, len(cases_by_docket_id), out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
