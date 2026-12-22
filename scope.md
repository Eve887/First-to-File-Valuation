# Scope

Last updated: 2026-11-26

## Company universe

Core five (used for all phases, including share-price work in Phase 6):

- Sun Pharmaceutical Industries Ltd.
- Dr. Reddy's Laboratories Ltd.
- Lupin Ltd.
- Aurobindo Pharma Ltd.
- Zydus Lifesciences Ltd. (formerly Cadila Healthcare)

Optional add-ons (useful for the linking dataset; some are unlisted so are
excluded from share-price/event-study work):

- Cipla, Glenmark, Alembic, Torrent, MSN, Hetero, Natco, Intas

## Time window

PIV submissions from 2010 to present are the primary modeling window.
Rows in the FDA Paragraph IV list dated before the 2003 MMA amendments
("Pre-MMA") follow different legal rules and are flagged (`pre_mma=true`)
rather than silently dropped — they are excluded from the main valuation
model later but kept in `piv_list.csv` for completeness.

## Phase 3 pilot company: Sun Pharma

Chosen 2026-11-26 after a live CourtListener count check (nature of suit
835, "Patent – ANDA") across the five core companies, using a single
party-name string per company (not yet alias-expanded):

| Company          | ANDA-patent docket count |
|-------------------|--------------------------|
| Aurobindo Pharma  | 172                      |
| Lupin             | 167                      |
| Zydus             | 159                      |
| Sun Pharma        | 124                      |
| Dr. Reddy's       | 119                      |

Sun Pharma was picked over the lower-count Dr. Reddy's because it is the
most-covered company for BSE/NSE first-to-file announcements, which the
roadmap uses as direct confirming evidence (Section 2) — a moderate case
count plus a rich public-disclosure trail makes for the most informative
~20-drug hand-reviewed pilot. This selection is recorded here for Phase 3;
no Phase 3 work has started yet.

## Current phase

Phase 0 (this file + `company_aliases.csv`) and Phase 1 (FDA Paragraph IV
list ingestion, see `src/01_fetch_piv_sources.py` through
`src/04_audit_piv_list.py`). Phases 2–7 are not yet started.
