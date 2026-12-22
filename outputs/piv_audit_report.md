# PIV List Integrity Audit

## piv_list.csv (latest snapshot)

- Total rows: 1650
- Schema OK: True
- Duplicate row_ids within a single snapshot: 0
- Pre-MMA rows (flagged, excluded from main model later): 241
- Rows with no NDA number (row_id used a fallback key): 82
- Rows with an unrecognized 180-day status token: 2
  - Sample anomalous status_raw values: ['Extinguished Eligible Deferred', '40 u/100 mL - Extinguished']
- Rows with a per-strength multi-value date field left unparsed (raw preserved in *_raw columns): 11
- Blank `date_of_submission`: 248 total (241 explained by pre_mma flag, 6 had unparseable raw text — see samples below, 1 had every other date/status field blank too — likely un-marked pre-MMA rows in an older PDF export that predates FDA's literal 'Pre-MMA' text marker (see _row_is_fully_blank_except_identity docstring), 0 fully unexplained)
  - Sample unparseable raw values: ['PIV received prior to 2/5/2009']
  - By snapshot: {'2026-10-27': 1}
- Blank `drug_name`: 0
- Blank `dosage_form`: 0
- Blank `strength`: 0
- Blank `nda_number`: 82
  - Of these, 82 are correctly flagged via `row_id_fallback`; 0 are NOT flagged (inconsistency — investigate)
- Blank `decision_posting_date`: 578 total (85 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 493 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)
- Blank `first_applicant_approval_date`: 873 total (352 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 521 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)
- Blank `first_commercial_marketing_date`: 1238 total (630 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 608 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)
- Blank `last_qualifying_patent_expiration`: 300 total (52 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 248 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)

## piv_history.csv (all snapshots)

- Total rows: 11539
- Schema OK: True
- Duplicate row_ids within a single snapshot: 0
- Pre-MMA rows (flagged, excluded from main model later): 1451
- Rows with no NDA number (row_id used a fallback key): 656
- Rows with an unrecognized 180-day status token: 8
  - Sample anomalous status_raw values: ['Extinguished Eligible Deferred', '40 u/100 mL - Extinguished', 'Extingushed Deferred', 'Exinguished Non-Forfeiture']
- Rows with a per-strength multi-value date field left unparsed (raw preserved in *_raw columns): 56
- Blank `date_of_submission`: 1994 total (1451 explained by pre_mma flag, 55 had unparseable raw text — see samples below, 488 had every other date/status field blank too — likely un-marked pre-MMA rows in an older PDF export that predates FDA's literal 'Pre-MMA' text marker (see _row_is_fully_blank_except_identity docstring), 0 fully unexplained)
  - Sample unparseable raw values: ['PIV received prior to 2/5/2009', '6/272016', '3/27/20025']
  - By snapshot: {'2026-10-27': 1, '2019-12-03': 240, '2020-12-01': 242, '2022-01-11': 1, '2023-02-20': 1, '2023-03-20': 1, '2024-11-25': 1, '2025-11-11': 1}
- Blank `drug_name`: 0
- Blank `dosage_form`: 0
- Blank `strength`: 0
- Blank `nda_number`: 656
  - Of these, 656 are correctly flagged via `row_id_fallback`; 0 are NOT flagged (inconsistency — investigate)
- Blank `decision_posting_date`: 5261 total (2149 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 3112 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)
- Blank `first_applicant_approval_date`: 7024 total (3846 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 3178 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)
- Blank `first_commercial_marketing_date`: 9160 total (5729 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 3431 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)
- Blank `last_qualifying_patent_expiration`: 3399 total (1423 with date_of_submission before 2019-06-18 — plausibly the documented known_gap, though FDA's caveat doesn't guarantee a hard cutoff; 1976 submitted on/after 2019-06-18 or with blank date_of_submission themselves — may simply mean no 180-day decision has happened yet, not a gap)

## Snapshots included

- 2019-12-03: 1259 rows
- 2020-12-01: 1308 rows
- 2022-01-11: 1357 rows
- 2023-02-20: 1433 rows
- 2023-03-20: 1435 rows
- 2024-11-25: 1523 rows
- 2025-11-11: 1574 rows
- 2026-10-27: 1650 rows
