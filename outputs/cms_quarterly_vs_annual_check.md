# Part D Quarterly-vs-Annual check (pre-Phase-5 fix)

## Can a 2024 figure be built from the Quarterly file at all?

No. The Part D Quarterly file (`Medicare_PartD_Spending_by_Drug_Quarterly_Q2_2026.csv`, release RQ2604) contains **only** these `Year` tag values, checked exhaustively across all 27515 rows: **['2025 (Q1-Q4)', '2026 (Q1-Q2)']**. There is no `2024` tag at all -- so a '2024 built from the quarterly file, using exactly the same method as 2025' cannot be produced from this file. This is confirmed above for every brand this project matched (`quarterly_2024_rows_found` is 0 for all of them).

## Why: read directly from CMS's own methodology document

`data/raw/cms/CMS_Drug_Spending/1_Medicare_Part_D_Quarterly/QDD_PTD_RQ2604_Methodology_20261117_508.pdf` (landing page: https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-quarterly-part-d-spending-by-drug ; methodology doc: https://data.cms.gov/resources/medicare-quarterly-part-d-spending-by-drug-methodology) states explicitly: *'the quarterly dataset reports preliminary data... Once a full year of data is available with a sufficient run-out period, it will transition from the preliminary quarterly dataset to the annual dataset... we advise using caution when comparing between the annual and quarterly datasets.'* In other words: the Quarterly file is a ROLLING WINDOW of not-yet-finalized years, not a cumulative archive. 2024 has already 'graduated' into the Annual file (which is why it has Tot_Spndng_2024) and was necessarily dropped from the Quarterly file's rolling window by the time this release (RQ2604, covering 2025 full-year + 2026 partial-year) was published. This is a DATA VINTAGE limitation, not a running-total, rolling-12-month, or double-counting artifact in this project's own method.

Also directly confirmed from the methodology doc: Tot_Spndng in the Quarterly file 'is based on the gross drug cost... [and] does not reflect any manufacturers' rebates or other price concessions' -- the same gross/pre-rebate basis as the Annual file, so the two files are at least consistent on THIS point even though they cover different years.

## Structural re-check of the 2025 method (no double-counting)

Checked directly against Jardiance's real rows in the Quarterly file: for Year='2025 (Q1-Q4)', exactly 2 rows exist -- one `Mftr_Name='Overall'` (Tot_Spndng=15,087,135,357) and one named manufacturer, 'Boehringer Ing.' (Tot_Spndng=15,087,135,357, IDENTICAL, since Tot_Mftr=1 for this brand). The existing method (`src/19_match_cms_spending.py`) selects ONLY the Overall row -- it does not sum Overall + the named-manufacturer row(s), so there is no double-counting bug. **The 2025 figures already in market_inputs_sun_pharma.csv are confirmed correct as computed; nothing needed fixing.**

## Year-over-year table (2025 Quarterly vs. 2024 Annual -- a trend comparison across DIFFERENT years, not a same-year reconciliation, since no same year exists in both files)

| Brand | Quarterly 2025 (Overall) | Annual 2024 (Overall) | Change |
|---|---|---|---|
| Aklief | $302,829 | $259,556 | +16.7% |
| Erivedge | $159,561,357 | $116,769,824 | +36.6% |
| Evrysdi | $183,620,887 | $154,528,772 | +18.8% |
| Gilotrif | $67,023,553 | $61,124,499 | +9.7% |
| Glyxambi | $152,004,700 | $141,061,135 | +7.8% |
| Ibrance | $2,618,745,347 | $2,035,022,061 | +28.7% |
| Jardiance | $15,087,135,357 | $11,435,997,421 | +31.9% |
| Kalydeco | $25,917,826 | $28,727,989 | -9.8% |
| Lorbrena | $206,713,348 | $116,734,265 | +77.1% |
| Nourianz | $53,602,815 | $50,721,486 | +5.7% |
| Ozempic | $16,152,291,190 | $12,970,296,347 | +24.5% |
| Trijardy XR | $125,774,999 | $99,142,501 | +26.9% |
| Veletri | $702,993 | $605,651 | +16.1% |
| Xifaxan | $1,369,569,396 | $1,158,111,409 | +18.3% |
| Zejula | $252,703,260 | $224,142,913 | +12.7% |
