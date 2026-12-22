"""
Phase 1, stage 2: fetch historical snapshots of the FDA Paragraph IV list via
the Wayback Machine, so status changes over time (e.g. Eligible -> Forfeited)
can be tracked in piv_history.csv.

FDA only started offering the list as Excel in the last month or two (as of
this writing), so every historical snapshot is PDF-only — 03_parse_piv_list.py
handles PDF extraction for these.

Usage:
    python src/02_fetch_historical_piv_snapshots.py [--dry-run] [--years 2020,2024]

Exit codes:
    0 - at least one requested year fetched (or already checkpointed) successfully
    1 - every requested year failed
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Optional

from common import (
    DATA_RAW,
    FetchEvidence,
    atomic_write_json,
    fetch_with_retries,
    load_json,
    make_session,
    setup_logging,
    sha256_file,
    utc_now_iso,
    validate_pdf,
    validate_xlsx,
    write_evidence_sidecar,
)

STAGE = "02_fetch_historical_piv_snapshots"

FDA_PAGE_URL = (
    "https://www.fda.gov/drugs/abbreviated-new-drug-application-anda/"
    "patent-certifications-and-suitability-petitions"
)
CDX_API = "http://web.archive.org/cdx/search/cdx"
HISTORICAL_DIR = DATA_RAW / "historical"
CHECKPOINT_PATH = HISTORICAL_DIR / "_checkpoint.json"

DEFAULT_YEARS = list(range(2019, 2026))  # 2026 is covered by the "current" fetch

MEDIA_LINK_RE = re.compile(
    r'<a[^>]*href="(?P<href>[^"]*media/\d+/download[^"]*)"[^>]*>(?P<text>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)


def find_year_snapshot(session, year: int, logger) -> Optional[tuple[str, str]]:
    """Returns (timestamp, archived_page_url) for the latest HTTP-200 snapshot
    of the FDA PIV page in the given year, or None if none found."""
    params = {
        "url": FDA_PAGE_URL,
        "output": "json",
        "filter": "statuscode:200",
        "from": str(year),
        "to": str(year),
        "collapse": "timestamp:8",
    }
    resp = fetch_with_retries(session, CDX_API + "?" + "&".join(f"{k}={v}" for k, v in params.items()), logger)
    data = resp.json()
    if len(data) <= 1:
        logger.warning("No %s snapshots found for year %d", FDA_PAGE_URL, year)
        return None
    rows = data[1:]
    rows.sort(key=lambda r: r[1])
    timestamp = rows[-1][1]
    archived_url = f"http://web.archive.org/web/{timestamp}/{FDA_PAGE_URL}"
    return timestamp, archived_url


def extract_piv_media_href(html: str, logger) -> Optional[str]:
    """Finds the Paragraph IV list download link among all media links on an
    archived FDA page (the page also links unrelated documents like the
    180-Day Exclusivity Q&A and OGD suitability reports)."""
    candidates = []
    for m in MEDIA_LINK_RE.finditer(html):
        text = re.sub(r"<[^>]+>", " ", m.group("text")).strip()
        if "paragraph iv" in text.lower():
            candidates.append((m.group("href"), text))
    if not candidates:
        logger.warning("No 'Paragraph IV' media link found on archived page")
        return None
    # Multiple anchors usually point at the same href (link + button); dedupe.
    hrefs = list(dict.fromkeys(href for href, _ in candidates))
    if len(hrefs) > 1:
        logger.warning("Multiple distinct Paragraph IV media links found: %s — using the first", hrefs)
    return hrefs[0]


def to_raw_capture_url(wayback_href: str, timestamp: str) -> str:
    """Converts a scraped '/web/<ts>/https://...' href into an absolute
    web.archive.org URL requesting the raw (id_) capture, to avoid any
    Wayback toolbar injection on the binary file."""
    href = wayback_href
    if href.startswith("/web/"):
        href = "http://web.archive.org" + href
    m = re.match(r"(http://web\.archive\.org/web/)(\d+)(?:id_)?(/.*)", href)
    if m:
        return f"{m.group(1)}{m.group(2)}id_{m.group(3)}"
    return href


def find_direct_media_captures(session, media_id: str, year: int, logger) -> list[str]:
    """Queries CDX directly for a media resource's own capture history in a
    year (not via the HTML page), since Wayback's page-embedded links
    sometimes redirect to the 'nearest' capture even when it's corrupted,
    while a different direct capture of the same resource is intact."""
    params = {
        "url": f"fda.gov/media/{media_id}/download*",
        "output": "json",
        "from": str(year),
        "to": str(year),
        "filter": "statuscode:200",
    }
    resp = fetch_with_retries(session, CDX_API + "?" + "&".join(f"{k}={v}" for k, v in params.items()), logger)
    data = resp.json()
    if len(data) <= 1:
        return []
    rows = sorted(data[1:], key=lambda r: r[1], reverse=True)  # most recent first
    return [r[1] for r in rows]


def try_download_and_validate(session, capture_url: str, snap_dir: Path, logger) -> Optional[Path]:
    """Downloads one candidate capture URL and validates it. Returns the
    final validated path, or None (leaving any quarantined file behind as
    evidence) if validation fails."""
    file_resp = fetch_with_retries(session, capture_url, logger)
    tmp_path = snap_dir / "download.tmp"
    with open(tmp_path, "wb") as f:
        f.write(file_resp.content)

    if tmp_path.read_bytes()[:5] == b"%PDF-":
        dest_path = snap_dir / "piv_list_historical.pdf"
        tmp_path.replace(dest_path)
        is_valid = validate_pdf(dest_path, logger)
    else:
        dest_path = snap_dir / "piv_list_historical.xlsx"
        tmp_path.replace(dest_path)
        is_valid = validate_xlsx(dest_path, logger)

    if not is_valid:
        quarantined_path = dest_path.with_name(dest_path.name + f".invalid_{capture_url.split('/web/')[-1][:14]}")
        dest_path.replace(quarantined_path)
        logger.warning("Candidate %s failed validation — quarantined as %s", capture_url, quarantined_path.name)
        return None

    return dest_path, file_resp


def fetch_one_year(session, year: int, dry_run: bool, logger) -> Optional[dict]:
    snapshot = find_year_snapshot(session, year, logger)
    if not snapshot:
        return None
    timestamp, archived_page_url = snapshot

    if dry_run:
        logger.info("[dry-run] year %d -> snapshot %s (%s)", year, timestamp, archived_page_url)
        return {"status": "dry_run", "timestamp": timestamp, "page_url": archived_page_url}

    page_resp = fetch_with_retries(session, archived_page_url, logger)
    media_href = extract_piv_media_href(page_resp.text, logger)
    if not media_href:
        logger.error("Year %d: could not locate a Paragraph IV media link on %s", year, archived_page_url)
        return {"status": "failed", "reason": "no_media_link", "timestamp": timestamp}

    snap_dir = HISTORICAL_DIR / f"{year}_{timestamp}"
    snap_dir.mkdir(parents=True, exist_ok=True)

    primary_capture_url = to_raw_capture_url(media_href, timestamp)
    candidates = [primary_capture_url]

    media_id_match = re.search(r"media/(\d+)/download", media_href)
    if media_id_match:
        try:
            direct_timestamps = find_direct_media_captures(session, media_id_match.group(1), year, logger)
            for ts in direct_timestamps:
                direct_url = f"http://web.archive.org/web/{ts}id_/https://www.fda.gov/media/{media_id_match.group(1)}/download"
                if direct_url not in candidates:
                    candidates.append(direct_url)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Year %d: could not query direct media captures (%s)", year, exc)

    result_path = None
    result_resp = None
    used_url = None
    for candidate_url in candidates:
        attempt = try_download_and_validate(session, candidate_url, snap_dir, logger)
        if attempt is not None:
            result_path, result_resp = attempt
            used_url = candidate_url
            break
        logger.warning(
            "Year %d: candidate %s was invalid — trying next alternate capture if any", year, candidate_url
        )

    if result_path is None:
        logger.error(
            "Year %d: all %d candidate capture(s) failed validation (primary page-linked capture "
            "plus any direct CDX alternates) — see quarantined .invalid_* files in %s",
            year, len(candidates), snap_dir,
        )
        return {"status": "failed", "reason": "all_candidates_invalid", "timestamp": timestamp, "candidates_tried": len(candidates)}

    evidence = FetchEvidence(
        original_url=used_url,
        local_path=str(result_path),
        retrieval_timestamp_utc=utc_now_iso(),
        http_status=result_resp.status_code,
        content_type=result_resp.headers.get("Content-Type"),
        content_length=int(result_resp.headers.get("Content-Length") or len(result_resp.content)),
        sha256=sha256_file(result_path),
        referrer=archived_page_url,
    )
    write_evidence_sidecar(evidence)

    logger.info(
        "Year %d: fetched %s (used %s, %d bytes, sha256=%s)",
        year, result_path.name, used_url, evidence.content_length, evidence.sha256[:12],
    )
    return {
        "status": "done",
        "timestamp": timestamp,
        "page_url": archived_page_url,
        "file_path": str(result_path),
        "capture_url_used": used_url,
        "sha256": evidence.sha256,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print planned snapshot fetches without fetching")
    parser.add_argument(
        "--years", type=str, default=None,
        help="Comma-separated years to fetch (default: 2019-2025, one per year)",
    )
    parser.add_argument("--force", action="store_true", help="Re-fetch years already marked done in the checkpoint")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    years = [int(y) for y in args.years.split(",")] if args.years else DEFAULT_YEARS
    logger.info("Starting %s (dry_run=%s, years=%s)", STAGE, args.dry_run, years)

    HISTORICAL_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint = load_json(CHECKPOINT_PATH, {})

    session = make_session()
    succeeded, failed = [], []

    for year in years:
        key = str(year)
        if not args.dry_run and not args.force and checkpoint.get(key, {}).get("status") == "done":
            logger.info("Year %d already fetched (checkpoint) — skipping", year)
            succeeded.append(year)
            continue

        try:
            result = fetch_one_year(session, year, args.dry_run, logger)
        except Exception as exc:  # noqa: BLE001
            logger.error("Year %d: unexpected failure: %s", year, exc)
            result = {"status": "failed", "reason": str(exc)}

        if result is None:
            result = {"status": "failed", "reason": "no_snapshot_found"}

        if not args.dry_run:
            checkpoint[key] = result
            atomic_write_json(CHECKPOINT_PATH, checkpoint)

        if result["status"] in ("done", "dry_run"):
            succeeded.append(year)
        else:
            failed.append(year)

    logger.info("Succeeded years: %s", succeeded)
    if failed:
        logger.warning("Failed years: %s", failed)

    if not succeeded:
        logger.error("All requested years failed — blocking failure")
        return 1

    logger.info("%s complete", STAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
