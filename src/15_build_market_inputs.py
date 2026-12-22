"""
Phase 4, stage 1: build data/final/market_inputs_sun_pharma.csv (and its
.xlsx export), the market-size/value-driver table behind every row in
ftf_links.csv -- one market_inputs row per ftf_links.csv row, keyed by
(piv_row_id, docket_id), so the two files always have the same row count
and the same row identities (rebuilt 2026-11-29 after a prior version had
one row per distinct DRUG instead and was silently missing some ftf_links.csv
rows entirely -- see docs/decision_log.md).

This script does NOT do its own research -- it applies a hand-researched
dataset (ROWS below) built directly in the main session via SEC EDGAR full
text search, company annual reports/earnings releases, FDA's First Generic
Drug Approvals list, FDA's List of Authorized Generic Drugs, Drugs@FDA, and
targeted legal-news searches for litigation status. Every figure carries a
source URL and the year/period it refers to; see docs/decision_log.md for
the full research writeup, what's missing, and why (e.g. CMS's Medicare
Part D Spending by Drug portal was not usable this session -- the user is
downloading it separately, see README).

No live web/API calls happen here -- this just assembles and writes the
table, so it is fast, offline, and safe to re-run.

Usage:
    python src/15_build_market_inputs.py
"""
from __future__ import annotations

import csv
import sys

from common import DATA_FINAL, OUTPUTS, setup_logging, validate_xlsx

STAGE = "15_build_market_inputs"

FIELDNAMES = [
    "piv_row_id", "docket_id", "row_type", "drug_name", "rld_name", "nda_number",
    "value_group", "confidence", "applicant_full_name",
    "brand_us_sales_usd", "brand_global_sales_usd", "sales_year",
    "sales_source_url", "sales_source_type", "sales_note",
    "authorized_generic", "authorized_generic_source_url",
    "expected_sharers", "expected_sharers_note",
    "expected_launch_date", "launch_date_basis", "launch_date_source_url",
    "litigation_status", "litigation_status_source_url",
    "exclusivity_status", "zero_value_flag", "zero_value_reason",
    "generic_launch_date", "generic_launch_date_source_url",
    "sun_reported_revenue_usd", "sun_reported_revenue_source_url",
    "notes",
]

AG_LIST_URL = "https://www.fda.gov/media/77725/download"
AG_NOTE = "Not found in FDA's List of Authorized Generic Drugs (as of October 5, 2026 edition) under any of its NDA/brand names."

ROWS = [
    # ---- FULL TREATMENT: FUTURE_LIKELY / FUTURE_UNCLEAR rows ----
    {
        "piv_row_id": "Empagliflozin, Linagliptan and Metformin Hydrochloride|Extended-release Tablets|5 mg/2.5 mg/1 g, 10 mg/5 mg/1 g, 12.5 mg/5 mg/1 g, 25 mg/5 mg/1 g|212614|Trijardy XR",
        "docket_id": "17532069",
        "row_type": "FULL", "drug_name": "Empagliflozin, Linagliptan and Metformin Hydrochloride",
        "rld_name": "Trijardy XR", "nda_number": "212614", "value_group": "FUTURE_LIKELY",
        "confidence": "PROBABLE", "applicant_full_name": "Boehringer Ingelheim Pharmaceuticals Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "https://www.boehringer-ingelheim.com/annualreport/2025/files/Boehringer-Ingelheim-Annual-Report-Highlights-2025.pdf",
        "sales_source_type": "none_found",
        "sales_note": "Boehringer Ingelheim (private) only discloses a combined 'JARDIANCE family' figure (EUR 8,785M global, 2025) covering Jardiance+Glyxambi+Synjardy+Trijardy XR together; not apportionable to Trijardy XR alone without guessing a split.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "Matches PIV list num_andas_submitted=1 for this NDA/strength.",
        "expected_launch_date": "2034-04-03", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "https://www.lawstreetmedia.com/news/health/patent-infringement-alleged-in-case-over-4-diabetes-treatments/",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.lawstreetmedia.com/news/health/patent-infringement-alleged-in-case-over-4-diabetes-treatments/",
        "exclusivity_status": "NON-FORFEITURE", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Settlement (same suit covering Jardiance/Glyxambi/Synjardy XR/Trijardy XR, docket 14580064): Sun enjoined from infringing the patents-in-suit until expiration -- no early-entry date negotiated per sources found.",
    },
    {
        "piv_row_id": "Istradefylline|Tablets|20 mg and 40 mg|22075|Nourianz",
        "docket_id": "71907771",
        "row_type": "FULL", "drug_name": "Istradefylline", "rld_name": "Nourianz",
        "nda_number": "22075", "value_group": "FUTURE_LIKELY", "confidence": "PROBABLE",
        "applicant_full_name": "Kyowa Kirin Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "9000000", "sales_year": "2025",
        "sales_source_url": "https://ir.kyowakirin.com/en/library/annual/main/01/teaserItems1/0/linkList/0/link/Integrated%20report%202024_EN_rev.pdf",
        "sales_source_type": "company_annual_report",
        "sales_note": "Kyowa Kirin FY2025 integrated report: Nourianz global product sales grew to ~JPY 1 billion (~$9M), from ~JPY 0.4 billion (~$3.6M) the prior year. Figure is global, not US-specific; US-only breakout not found. Niche product relative to Kyowa Kirin's much larger total North America revenue.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "Matches PIV list num_andas_submitted=1.",
        "expected_launch_date": "2028-01-28", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "", "litigation_status": "OPEN",
        "litigation_status_source_url": "",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Suit (Kyowa Kirin v. Sun, docket 71907771) filed 2025-11-13 -- very recent, no settlement/decision news found yet.",
    },
    {
        "piv_row_id": "Ivacaftor|Tablets|150 mg|203188|Kalydeco",
        "docket_id": "17383331",
        "row_type": "FULL", "drug_name": "Ivacaftor", "rld_name": "Kalydeco",
        "nda_number": "203188", "value_group": "FUTURE_LIKELY", "confidence": "PROBABLE",
        "applicant_full_name": "Vertex Pharmaceuticals Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "https://www.sec.gov/Archives/edgar/data/875320/000087532026000056/vrtx-20251231.htm",
        "sales_source_type": "none_found",
        "sales_note": "RECHECKED 2026-11-29: Vertex's FY2025 10-K (Note Q, Segment Information) confirms Kalydeco is still bundled into 'Other product revenues' with Orkambi and Symdeko/Symkevi ($820.1M combined for 2025, after backing out Casgevy $115.8M and Journavx $59.6M from that line) -- Kalydeco alone is not separately disclosed in the 10-K, earnings release, or investor materials checked.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "Matches PIV list num_andas_submitted=1. Drugs@FDA's overview for NDA 203188 (150mg tablets) lists zero approved generic ANDAs from anyone as of this research.",
        "expected_launch_date": "", "launch_date_basis": "SETTLEMENT_ENTRY_DATE",
        "launch_date_source_url": "https://www.patsnap.com/resources/blog/litigation/vertex-v-sun-pharma-lupin-kalydeco-ivacaftor-patent-dispute-patsnap/",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.patsnap.com/resources/blog/litigation/vertex-v-sun-pharma-lupin-kalydeco-ivacaftor-patent-dispute-patsnap/",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Vertex v. Sun settled and licensed (claims/counterclaims dismissed without prejudice); exact entry date is confidential, not publicly disclosed. A separate Vertex v. Lupin suit over the SAME brand (different dosage form, oral granules) went to trial and Lupin won on non-infringement (8/24/2026, Vertex appealed 10/9/2026) -- that outcome does not apply to this NDA/strength or to Sun.",
    },
    {
        "piv_row_id": "Lorlatinib|Tablets|25 mg and 100 mg|210868|Lorbrena",
        "docket_id": "74907916",
        "row_type": "FULL", "drug_name": "Lorlatinib", "rld_name": "Lorbrena",
        "nda_number": "210868", "value_group": "FUTURE_LIKELY", "confidence": "PROBABLE",
        "applicant_full_name": "Pfizer Inc",
        "brand_us_sales_usd": "407000000", "brand_global_sales_usd": "1023000000", "sales_year": "2025",
        "sales_source_url": "https://s206.q4cdn.com/795948973/files/doc_financials/2025/q4/Q4-2025-PFE-Earnings-Release.pdf",
        "sales_source_type": "company_10k",
        "sales_note": "Pfizer FY2025 results: Lorbrena US revenue $407M (+33% vs $306M in 2024); worldwide $1,023M (+40% operationally vs $731M in 2024). RECONFIRMED 2026-11-29 directly from Pfizer's FY2025 earnings release revenue-by-product table (Oncology segment, US/International columns).",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "Matches PIV list num_andas_submitted=1.",
        "expected_launch_date": "", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "https://news.bloomberglaw.com/ip-law/pfizer-sues-sun-pharmaceuticals-to-block-copies-of-cancer-drug",
        "litigation_status": "OPEN",
        "litigation_status_source_url": "https://news.bloomberglaw.com/ip-law/pfizer-sues-sun-pharmaceuticals-to-block-copies-of-cancer-drug",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Pfizer sued Sun in Oct 2026 over 4 patents (compound patent expires March 2033; three crystalline-form patents expire July 2036-Oct 2038 per the complaint, more granular than the PIV list's single 2038-10-04 figure). Case is active (docket 1:2026cv01270, D. Del.), no settlement reported as of this research.",
    },
    {
        "piv_row_id": "Niraparib Tosylate|Tablets|100 mg, 200 mg and 300 mg|214876|Zejula",
        "docket_id": "71388646",
        "row_type": "FULL", "drug_name": "Niraparib Tosylate", "rld_name": "Zejula",
        "nda_number": "214876", "value_group": "FUTURE_LIKELY", "confidence": "PROBABLE",
        "applicant_full_name": "GlaxoSmithKline LLC",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "734400000", "sales_year": "2025",
        "sales_source_url": "https://www.gsk.com/media/g0lnid23/fy-2025-results-announcement.pdf",
        "sales_source_type": "company_annual_report",
        "sales_note": "GSK FY2025 results: Zejula sales GBP 557M (declining, driven by a US FDA label restriction + IRA Part D pricing impact). Converted to USD at the 2025 average GBP/USD rate of 1.3184 (source: poundsterlinglive.com 2025 history) -- GBP 557M x 1.3184 = ~$734.4M. RECHECKED 2026-11-29: GSK's FY2025 20-F and results announcement narrative discuss US performance qualitatively (\"in the US, sales decreased driven by ongoing volume reductions... including impacts of an FDA labelling update\") but do not publish a separate US-dollar figure for Zejula in any of the documents checked (20-F, FY2025/Q2/Q3 results announcements) -- still global-only, same limitation as before.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "Matches PIV list num_andas_submitted=1.",
        "expected_launch_date": "", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "https://news.bloomberglaw.com/ip-law/gsk-merck-astrazeneca-sue-sun-over-zejula-cancer-drug-copies",
        "litigation_status": "OPEN",
        "litigation_status_source_url": "https://news.bloomberglaw.com/ip-law/gsk-merck-astrazeneca-sue-sun-over-zejula-cancer-drug-copies",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "GSK received Sun's Paragraph IV notice Aug 2025, filed suit 9/19/2025 (D. Del.) over 4 patents co-owned/licensed with Merck and AstraZeneca. Separately, an AstraZeneca-GSK royalty dispute over Zejula/niraparib settled July 2026 -- that is a different, unrelated royalty matter between the brand co-owners, not the Sun ANDA litigation.",
    },
    {
        "piv_row_id": "Rifaximin|Tablets|200 mg|21361|Xifaxan",
        "docket_id": "14995782",
        "row_type": "FULL", "drug_name": "Rifaximin", "rld_name": "Xifaxan",
        "nda_number": "21361", "value_group": "FUTURE_LIKELY", "confidence": "PROBABLE",
        "applicant_full_name": "Salix Pharmaceuticals Inc",
        "brand_us_sales_usd": "2212000000", "brand_global_sales_usd": "", "sales_year": "2025",
        "sales_source_url": "https://ir.bauschhealth.com/news-releases/2026/02-18-2026",
        "sales_source_type": "company_10k",
        "sales_note": "Bausch Health FY2025 results: Xifaxan product revenue $2,212M (85% of the Salix segment, which is entirely US GI product sales) -- this is the combined 200mg+550mg total; not split by strength in the disclosure, so this row (the 200mg product specifically) cannot be isolated from the 550mg figure.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "PIV list num_andas_submitted=1 for the 200mg strength. NOTE: the 550mg strength (same NDA, different PIV row) separately shows num_andas_submitted=1 too, with its own first-generic approval already granted to Actavis Laboratories FL (3/19/2026, per FDA's 2026 First Generic Drug Approvals list) -- not applicable to this 200mg row.",
        "expected_launch_date": "2028-01-01", "launch_date_basis": "SETTLEMENT_ENTRY_DATE",
        "launch_date_source_url": "https://ir.bauschhealth.com/news-releases/2020/09-22-2020-120037282",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://ir.bauschhealth.com/news-releases/2020/09-22-2020-120037282",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "2020 settlement (covering both 200mg and 550mg) gives Sun a royalty-free license to market starting January 1, 2028, or earlier only under specified conditions not detailed publicly, contingent on Sun's own ANDA being FDA-approved by then.",
    },
    {
        "piv_row_id": "Risdiplam|For Oral Solution|0.75 mg/mL|213535|Evrysdi",
        "docket_id": "69386219",
        "row_type": "FULL", "drug_name": "Risdiplam", "rld_name": "Evrysdi",
        "nda_number": "213535", "value_group": "FUTURE_UNCLEAR", "confidence": "POSSIBLE",
        "applicant_full_name": "Genentech Inc",
        "brand_us_sales_usd": "738200000", "brand_global_sales_usd": "2119100000", "sales_year": "2025",
        "sales_source_url": "https://assets.roche.com/f/176343/x/7bf0314a2a/260129_ir_fy25_en.pdf",
        "sales_source_type": "company_annual_report",
        "sales_note": "Roche FY2025 investor update: Evrysdi US sales CHF 612M (+10%), global CHF 1,757M (+13%), with a regional breakdown (US CHF 612M, Europe CHF 616M, Japan CHF 90M, International CHF 439M). Converted to USD at the 2025 average CHF/USD rate of 1.2062: US ~$738.2M, global ~$2,119.1M. RECONFIRMED 2026-11-29 directly from Roche's FY2025 Investor Update 'Top 20 best-selling pharmaceuticals' table (Evrysdi is #10, with its own US/Europe/Japan/International columns).",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "2", "expected_sharers_note": "PIV list num_andas_submitted=2 for this strength. Court records show more: four suits are consolidated for pretrial purposes naming Natco Pharma, three Zydus entities, AND two Sun Pharmaceutical Industries entities -- i.e. at least 3 distinct companies (Natco, Zydus, Sun) are litigating, more than the PIV list's '2' for this specific PIV row/strength. Recorded as a discrepancy, not reconciled.",
        "expected_launch_date": "", "launch_date_basis": "UNKNOWN",
        "launch_date_source_url": "", "litigation_status": "OPEN",
        "litigation_status_source_url": "",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Docket 69386219 (Genentech v. Sun, filed 2024-11-18) is one of (at least) six consolidated risdiplam ANDA suits. Active claim-construction opinion issued 2026-10-23 (crystalline Form A, U.S. Patent No. 9,586,955) -- litigation is ongoing, no settlement reported.",
    },
    {
        "piv_row_id": "Selenious Acid|Intravenous Solution|60 mcg/mL|209379|Selenious Acid",
        "docket_id": "68948308",
        "row_type": "FULL", "drug_name": "Selenious Acid", "rld_name": "Selenious Acid",
        "nda_number": "209379", "value_group": "FUTURE_UNCLEAR (60 mcg/mL strength specifically)",
        "confidence": "POSSIBLE", "applicant_full_name": "American Regent Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "",
        "sales_source_type": "none_found",
        "sales_note": "American Regent is a private subsidiary of Daiichi Sankyo (Japan) and does not separately disclose this hospital-administered IV product's revenue in any source checked. CMS Medicare Part D Spending by Drug (data.cms.gov) was attempted as a floor but the portal returned HTTP 403 for every path tried this session, including its own docs page -- confirmed via direct curl, not a tool-specific issue. Also, this is an IV/infusion product typically billed under Medicare Part B (physician-administered), not Part D (retail pharmacy), so Part D data may not even cover it. As of 2026-11-29, the user is downloading the CMS CSV directly -- not yet placed in data/raw/cms/ as of this rebuild; see docs/decision_log.md.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "5", "expected_sharers_note": "Matches PIV list num_andas_submitted=5 for the 60 mcg/mL strength specifically. The other two strengths of this same NDA have different counts (4 and 11) and are PAST (see below) -- see docs/decision_log.md.",
        "expected_launch_date": "2041-07-01", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.patsnap.com/resources/blog/litigation/american-regent-v-sun-pharma-selenious-acid-patent-litigation-patsnap/",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "American Regent v. Sun (consolidated In re Selenious Acid Litigation) closed January 2025; Sun enjoined from infringing patents 11,998,565 and 12,150,957. RECHECKED 2026-11-29 against Drugs@FDA/NDC Directory (src/17_recheck_past_classification.py): of 10 competing ANDAs referencing this strength's ingredient, none has both a final AP approval AND an NDC Directory marketing-start date yet -- consistent with value_group=FUTURE_UNCLEAR (unlike the other two strengths of this NDA, which do qualify as PAST).",
    },
    {
        "piv_row_id": "Semaglutide|Injection|2 mg/1.5 mL and 4 mg/3 mL|209637|Ozempic",
        "docket_id": "63136014",
        "row_type": "FULL", "drug_name": "Semaglutide", "rld_name": "Ozempic",
        "nda_number": "209637", "value_group": "FUTURE_UNCLEAR",
        "confidence": "POSSIBLE", "applicant_full_name": "Novo Nordisk Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "15400000000", "sales_year": "2025",
        "sales_source_url": "https://www.novonordisk.com/content/dam/nncorp/global/en/investors/pdfs/financial-results/2026/Q4-2025-investor-presentation-4Feb.pdf",
        "sales_source_type": "company_20f",
        "sales_note": "Novo Nordisk FY2025: Ozempic global sales ~$15.4B (+34% vs 2024), reported as DKK 127,089M (+6% in DKK, +10% at CER) in the full annual report. RECHECKED 2026-11-29 specifically for a US/product-level figure: Novo's FY2025 20-F (nvo-20251231.htm) and the company-level segment note confirm Novo reorganized reporting from 'North America Operations' to 'US Operations' effective FY2025 (US Operations total: DKK 173,166M, 43% of group growth) -- but this is a COMPANY-WIDE total, not product-specific, and per instruction is NOT used as a stand-in for Ozempic's US figure. No table breaking out Ozempic (or Rybelsus) sales specifically by US Operations vs. International Operations was found in the 20-F main document, the FY2025 results announcement, or the investor presentation checked this session -- recorded as a confirmed gap, not guessed.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "7", "expected_sharers_note": "FIXED 2026-11-29 (Ozempic deep check): this field previously held '1', which was actually the PIV list's num_andas_submitted for a DIFFERENT strength (2mg/3mL, matched to a different ftf_links.csv row removed 2026-11-29 -- that row's docket actually concerned Wegovy, not Ozempic). This row's OWN strength (2mg/1.5mL and 4mg/3mL) shows num_andas_submitted=7 on the PIV list -- that is the figure that belongs here, and is now used.",
        "expected_launch_date": "", "launch_date_basis": "SETTLEMENT_ENTRY_DATE",
        "launch_date_source_url": "https://news.bloomberglaw.com/ip-law/novo-settles-ozempic-patent-fight-with-three-more-generic-makers",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://news.bloomberglaw.com/ip-law/novo-settles-ozempic-patent-fight-with-three-more-generic-makers",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Docket 63136014 (Novo Nordisk A/S v. Sun, filed 2022-03-04) -- confirmed DRUG_VERIFIED on the brand name 'Ozempic' itself (not just the ingredient name), unlike the other Ozempic/Rybelsus candidate matched to docket 69135217, which complaint-text verification (fixed 2026-11-29) found was actually about Wegovy and was removed. Novo settled with Sun (among other generic challengers) after a reported ~957-day litigation; settlement terms, including any entry date, are confidential/not public. Compound patent expiry for Ozempic/Wegovy is 2032.",
    },
    {
        "piv_row_id": "Trifarotene|Cream|5e-05|211527|Aklief",
        "docket_id": "68180587",
        "row_type": "FULL", "drug_name": "Trifarotene", "rld_name": "Aklief",
        "nda_number": "211527", "value_group": "FUTURE_UNCLEAR", "confidence": "POSSIBLE",
        "applicant_full_name": "Galderma Laboratories LP",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "https://investors.galderma.com/news-releases/news-release-details/galderma-delivers-record-2025-results-net-sales-5207-billion-usd",
        "sales_source_type": "none_found",
        "sales_note": "Galderma FY2025 results disclose total company net sales ($5.207B) and the 'Therapeutic Dermatology' category (+50.2% at constant currency) but no Aklief-specific figure in the materials checked; Aklief is a smaller product within that category alongside Differin, Soolantra, etc. CMS Part D floor attempted but blocked (see Selenious Acid note).",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "2", "expected_sharers_note": "Matches PIV list num_andas_submitted=2.",
        "expected_launch_date": "2033-05-30", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "https://pharsight.greyb.com/drug/aklief",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.robinskaplan.com/newsroom/insights/generically-speaking-hatch-waxman-bulletin-2024-q3-anda-litigation-settlements",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "A Galderma v. Taro settlement was found (patents 9,084,778 and 9,498,465 held valid/enforceable, Taro enjoined, Taro's Paragraph IV certification and FDA final-approval path preserved) -- case-number correspondence to our specific docket (68180587) was not independently confirmed, flagged as a caveat. Independently-sourced generic-launch estimate (2033-05-30) matches the PIV list's patent expiry exactly.",
    },
    {
        "piv_row_id": "Vismodegib|Capsules|150 mg|203388|Erivedge",
        "docket_id": "70540931",
        "row_type": "FULL", "drug_name": "Vismodegib", "rld_name": "Erivedge",
        "nda_number": "203388", "value_group": "FUTURE_LIKELY", "confidence": "PROBABLE",
        "applicant_full_name": "Genentech Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "317200000", "sales_year": "2025",
        "sales_source_url": "https://assets.roche.com/f/176343/x/fca190f63e/fb25e.pdf",
        "sales_source_type": "company_annual_report",
        "sales_note": "Roche FY2025 Finance Report: Erivedge global sales CHF 263M (+0.6% vs CHF 260M in 2024). Converted to USD at the 2025 average CHF/USD rate of 1.2062 (source: poundsterlinglive.com 2025 history) -- CHF 263M x 1.2062 = ~$317.2M. RECHECKED 2026-11-29: confirmed directly against Roche's FY2025 Investor Update 'Top 20 best-selling pharmaceuticals' table, which DOES give a US/Europe/Japan/International breakdown for every product it lists (e.g. Evrysdi, above) -- but Erivedge does not appear in that top-20 list at all (its ~CHF 263M total is below the #20 cutoff, CellCept at CHF 385M), so no official US-specific figure for Erivedge exists in the materials Roche publishes at this granularity. Still global-only, not a global-used-as-US substitution.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "1", "expected_sharers_note": "Matches PIV list num_andas_submitted=1.",
        "expected_launch_date": "", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "https://www.patsnap.com/resources/blog/litigation/genentech-v-sun-pharma-vismodegib-patent-dispute-dismissed-patsnap-eureka/",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.patsnap.com/resources/blog/litigation/genentech-v-sun-pharma-vismodegib-patent-dispute-dismissed-patsnap-eureka/",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Case ran 2025-06-13 to 2026-02-25 and was dismissed rather than resulting in a reported monetary settlement; Genentech retains the right to re-assert the same or continuation patents if circumstances change. Treated as SETTLED (dismissal) rather than SUN_WON since no merits ruling was reported.",
    },
    {
        "piv_row_id": "Empagliflozin and Linagliptin|Tablets|10 mg/5 mg and 25 mg/5 mg|206073|Glyxambi",
        "docket_id": "14580064",
        "row_type": "FULL", "drug_name": "Empagliflozin and Linagliptin", "rld_name": "Glyxambi",
        "nda_number": "206073", "value_group": "FUTURE_UNCLEAR", "confidence": "POSSIBLE",
        "applicant_full_name": "Boehringer Ingelheim",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "https://www.boehringer-ingelheim.com/annualreport/2025/files/Boehringer-Ingelheim-Annual-Report-Highlights-2025.pdf",
        "sales_source_type": "none_found",
        "sales_note": "Same as Trijardy XR -- only a combined 'JARDIANCE family' figure (EUR 8,785M global, 2025) is disclosed; not apportionable to Glyxambi alone.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "9", "expected_sharers_note": "Matches PIV list num_andas_submitted=9 for this NDA/strength.",
        "expected_launch_date": "2034-06-11", "launch_date_basis": "PATENT_EXPIRY",
        "launch_date_source_url": "https://www.lawstreetmedia.com/news/health/patent-infringement-alleged-in-case-over-4-diabetes-treatments/",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.lawstreetmedia.com/news/health/patent-infringement-alleged-in-case-over-4-diabetes-treatments/",
        "exclusivity_status": "", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Same Oct 2021 suit and settlement as Trijardy XR/Jardiance (docket 14580064/17532069 family) -- Sun enjoined until patent expiry.",
    },
    {
        "piv_row_id": "Empagliflozin|Tablets|10 mg and 25 mg|204629|Jardiance",
        "docket_id": "14580064",
        "row_type": "FULL", "drug_name": "Empagliflozin", "rld_name": "Jardiance",
        "nda_number": "204629", "value_group": "FUTURE_UNCLEAR", "confidence": "POSSIBLE",
        "applicant_full_name": "Boehringer Ingelheim Pharmaceuticals Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "https://www.boehringer-ingelheim.com/annualreport/2025/files/Boehringer-Ingelheim-Annual-Report-Highlights-2025.pdf",
        "sales_source_type": "none_found",
        "sales_note": "NEW ROW 2026-11-29 (promoted from PAST_LIGHT to FULL after the authoritative recheck -- see notes). Same as Trijardy XR/Glyxambi -- Boehringer (private) only discloses a combined 'JARDIANCE family' figure (EUR 8,785M global, 2025); not apportionable to plain Jardiance alone.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "14", "expected_sharers_note": "Matches PIV list num_andas_submitted=14 for this NDA/strength -- the largest filer cohort of any row in this table.",
        "expected_launch_date": "", "launch_date_basis": "UNKNOWN",
        "launch_date_source_url": "",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.lawstreetmedia.com/news/health/patent-infringement-alleged-in-case-over-4-diabetes-treatments/",
        "exclusivity_status": "ELIGIBLE", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "RECLASSIFIED 2026-11-29: this row was previously treated as PAST (value_group) on a web-search claim that InvaGen Pharmaceuticals had an AB-rated generic 'appearing to be marketed'. Rechecked directly against Drugs@FDA (Submissions.txt) + NDC Directory (product.txt) via src/17_recheck_past_classification.py: Zydus (ANDA 212138, AP 2022-08-03) and InvaGen (ANDA 212330, AP 2026-09-22) both hold FINAL FDA approval, but NEITHER -- nor any of the other 7 ANDAs referencing this ingredient -- has an NDC Directory marketing-start date. No company has actually launched a plain-empagliflozin generic yet, despite approvals existing. Independently corroborated: the PIV list's own first_commercial_marketing_date field is blank for this NDA (only first_applicant_approval_date is populated), i.e. FDA's own tracking agrees approval has happened but launch has not. Moved back to FUTURE_UNCLEAR. Same Oct 2021 suit (docket 14580064) and settlement family as Glyxambi/Trijardy XR -- Sun itself is presumably enjoined on similar terms, though no Sun-specific entry date was found distinct from the combination-product terms already on file.",
    },
    {
        "piv_row_id": "Palbociclib|Capsules|75 mg, 100 mg and 125 mg|207103|Ibrance",
        "docket_id": "15005061",
        "row_type": "FULL", "drug_name": "Palbociclib", "rld_name": "Ibrance",
        "nda_number": "207103", "value_group": "FUTURE_UNCLEAR", "confidence": "POSSIBLE",
        "applicant_full_name": "Pfizer Inc",
        "brand_us_sales_usd": "2710000000", "brand_global_sales_usd": "4122000000", "sales_year": "2025",
        "sales_source_url": "https://s206.q4cdn.com/795948973/files/doc_financials/2025/q4/Q4-2025-PFE-Earnings-Release.pdf",
        "sales_source_type": "company_10k",
        "sales_note": "NEW ROW 2026-11-29 (promoted from PAST_LIGHT to FULL -- see notes). Pfizer FY2025 results (Oncology segment revenue table): Ibrance US revenue $2,710M (-4% vs $2,849M in 2024), worldwide $4,122M (-6% vs $4,367M in 2024), International $1,412M. Genuine US-specific figure, not a global figure used as a stand-in.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "12", "expected_sharers_note": "Matches PIV list num_andas_submitted=12.",
        "expected_launch_date": "", "launch_date_basis": "UNKNOWN",
        "launch_date_source_url": "",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.sec.gov/Archives/edgar/data/78003/000007800326000038/pfe-ars2026.pdf",
        "exclusivity_status": "EXTINGUISHED", "zero_value_flag": "YES",
        "zero_value_reason": "180-day exclusivity EXTINGUISHED per FDA PIV list (decision_posting_date 2023-04-18, no first_applicant_approval_date) -- forfeited for the whole 12-ANDA filer cohort before any approval triggered it. No filer holds exclusivity value here, regardless of launch status.",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "RECLASSIFIED 2026-11-29: this row was previously treated as PAST on an uncorroborated secondary-source claim ('Synthon approved 6/2/2024', from a drugs.com history page). Rechecked directly: Synthon has NO palbociclib application anywhere in Drugs@FDA's Applications.txt (checked all 17 of Synthon's on-file applications -- none reference this ingredient). Of the 11 actual competing ANDAs (Cipla, Eugia, Natco, Dr. Reddy's x2, Sun Pharm, Aizant, MSN, Zydus, Chia Tai Tianqing, Biocon), only Zydus (215570) has a final AP approval (2024-06-05); the other 10 are TA-only (tentative); NONE -- including Zydus -- has an NDC Directory marketing-start date. Independently corroborated by the PIV list's own first_applicant_approval_date being blank (consistent with exclusivity having been EXTINGUISHED before any approval was ever recorded for tracking purposes). Moved back to FUTURE_UNCLEAR. Litigation: Pfizer's 2026 Annual Report on Form 10-K/ARS confirms 'In December 2025, the Ibrance action was settled on terms not material to Pfizer' -- resolving the two 2019 dockets (15005061, 15669054) matched to this PIV row.",
    },
    {
        "piv_row_id": "Palbociclib|Capsules|75 mg, 100 mg and 125 mg|207103|Ibrance",
        "docket_id": "15669054",
        "row_type": "FULL", "drug_name": "Palbociclib", "rld_name": "Ibrance",
        "nda_number": "207103", "value_group": "FUTURE_UNCLEAR", "confidence": "POSSIBLE",
        "applicant_full_name": "Pfizer Inc",
        "brand_us_sales_usd": "2710000000", "brand_global_sales_usd": "4122000000", "sales_year": "2025",
        "sales_source_url": "https://s206.q4cdn.com/795948973/files/doc_financials/2025/q4/Q4-2025-PFE-Earnings-Release.pdf",
        "sales_source_type": "company_10k",
        "sales_note": "Duplicate docket for the same PIV row/drug as above (docket 15005061) -- same sales figures and reclassification apply; see that row's note for full detail.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "12", "expected_sharers_note": "Matches PIV list num_andas_submitted=12.",
        "expected_launch_date": "", "launch_date_basis": "UNKNOWN",
        "launch_date_source_url": "",
        "litigation_status": "SETTLED",
        "litigation_status_source_url": "https://www.sec.gov/Archives/edgar/data/78003/000007800326000038/pfe-ars2026.pdf",
        "exclusivity_status": "EXTINGUISHED", "zero_value_flag": "YES",
        "zero_value_reason": "180-day exclusivity EXTINGUISHED per FDA PIV list (decision_posting_date 2023-04-18, no first_applicant_approval_date) -- forfeited for the whole 12-ANDA filer cohort before any approval triggered it.",
        "generic_launch_date": "", "generic_launch_date_source_url": "",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "See the docket-15005061 row above for the full reclassification writeup (identical PIV row, second matched docket).",
    },
    # ---- PAST (light treatment): launch date + Sun-reported revenue only ----
    {
        "piv_row_id": "Afatinib Dimaleate|Tablets|20 mg, 30 mg and 40 mg|201292|Gilotrif",
        "docket_id": "6179004",
        "row_type": "PAST_LIGHT", "drug_name": "Afatinib Dimaleate", "rld_name": "Gilotrif",
        "nda_number": "201292", "value_group": "PAST", "confidence": "POSSIBLE",
        "applicant_full_name": "Boehringer Ingelheim",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "", "sales_source_type": "", "sales_note": "",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "", "expected_sharers_note": "",
        "expected_launch_date": "", "launch_date_basis": "", "launch_date_source_url": "",
        "litigation_status": "", "litigation_status_source_url": "",
        "exclusivity_status": "DEFERRED;NON-FORFEITURE", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "2026-07-14",
        "generic_launch_date_source_url": "Drugs@FDA Submissions.txt (ANDA 210750, Hetero Labs Ltd V, AP 2026-07-14) + NDC Directory product.txt (ANDA210750, STARTMARKETINGDATE 20260714, labeler Camber Pharmaceuticals) -- reconfirmed 2026-11-29 via src/17_recheck_past_classification.py.",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "First generic approved and marketed: Hetero Labs Ltd V (ANDA 210750). Apotex (210725) and MSN (210804) also hold final approvals but have no NDC marketing-start date yet. Sun's own ANDA does not appear in Drugs@FDA's Applications.txt for this NDA at all -- no Sun launch, no Sun revenue to report.",
    },
    {
        "piv_row_id": "Epoprostenol Sodium|Injection|0. 5m/vial and 1.5 mg/vial|22260|Veletri",
        "docket_id": "6421515",
        "row_type": "PAST_LIGHT", "drug_name": "Epoprostenol Sodium", "rld_name": "Veletri",
        "nda_number": "22260", "value_group": "PAST", "confidence": "PROBABLE",
        "applicant_full_name": "Actelion Pharmaceuticals US Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "", "sales_source_type": "", "sales_note": "",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "", "expected_sharers_note": "",
        "expected_launch_date": "", "launch_date_basis": "", "launch_date_source_url": "",
        "litigation_status": "", "litigation_status_source_url": "",
        "exclusivity_status": "DEFERRED", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "2021-01-16",
        "generic_launch_date_source_url": "Drugs@FDA Submissions.txt (ANDA 210473, Sun Pharm, AP 2021-01-15) + NDC Directory product.txt (STARTMARKETINGDATE 20210116, labeler Sun Pharmaceutical Industries, Inc.) -- reconfirmed 2026-11-29 via src/17_recheck_past_classification.py. Mylan (ANDA 213913, 2024-06-12/2024-09-25) and Gland (ANDA 219237, 2025-12-29/2025-12-29) also qualify as final-approved and marketed.",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Sun IS the first-generic applicant here, confirmed independently via Drugs@FDA + NDC Directory (ANDA 210473) as well as FDA's 2021 First Generic Drug Approvals list -- but no Sun press release or BSE/NSE announcement breaking out this product's revenue was found; it is a small, likely-bundled line within Sun's broader North America generics segment reporting.",
    },
    {
        "piv_row_id": "Midazolam|Intravenous|50 mg/50 mL and 100 mg/100 mL|211844|Midazolam in 0.9% Sodium Chloride",
        "docket_id": "61610176",
        "row_type": "PAST_LIGHT", "drug_name": "Midazolam", "rld_name": "Midazolam in 0.9% Sodium Chloride",
        "nda_number": "211844", "value_group": "PAST", "confidence": "PROBABLE",
        "applicant_full_name": "InfoRLife SA",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "", "sales_source_type": "", "sales_note": "",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "", "expected_sharers_note": "",
        "expected_launch_date": "", "launch_date_basis": "", "launch_date_source_url": "",
        "litigation_status": "", "litigation_status_source_url": "",
        "exclusivity_status": "ELIGIBLE", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "2023-05-19",
        "generic_launch_date_source_url": "Drugs@FDA Submissions.txt (ANDA 216159, Hikma, AP 2023-04-17) + NDC Directory product.txt (STARTMARKETINGDATE 20230519, labeler Hikma Pharmaceuticals USA Inc.) -- reconfirmed 2026-11-29 via src/17_recheck_past_classification.py. Gland/Fresenius Kabi/Sagent (ANDA 218993, 2024-08-12/2024-08-12) and B. Braun (ANDA 218454, 2025-05-01/2025-10-15) also qualify.",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "Hikma and Gland/Fresenius Kabi hold the approved/marketed generics, not Sun -- despite Sun being the Paragraph IV litigant (InfoRLife SA v. Sun, docket 61610176). Sun's own ANDA does not appear in Drugs@FDA's Applications.txt for this NDA. No Sun launch or revenue found.",
    },
    {
        "piv_row_id": "Selenious Acid|Intravenous Solution|12 mcg/2 mL|209379|Selenious Acid",
        "docket_id": "68948308",
        "row_type": "PAST_LIGHT", "drug_name": "Selenious Acid", "rld_name": "Selenious Acid",
        "nda_number": "209379", "value_group": "PAST", "confidence": "POSSIBLE",
        "applicant_full_name": "American Regent Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "", "sales_source_type": "", "sales_note": "",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "", "expected_sharers_note": "",
        "expected_launch_date": "", "launch_date_basis": "", "launch_date_source_url": "",
        "litigation_status": "", "litigation_status_source_url": "",
        "exclusivity_status": "UNDETERMINED", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "2025-07-08",
        "generic_launch_date_source_url": "Drugs@FDA Submissions.txt (ANDA 219629, Gland, AP 2025-07-08) + NDC Directory product.txt (STARTMARKETINGDATE 20250708, labeler Gland Pharma Limited) -- added 2026-11-29 (this row previously had no market_inputs entry at all) via src/17_recheck_past_classification.py.",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "NEW ROW 2026-11-29 -- this ftf_links.csv row (one of three Selenious Acid strengths) previously had no corresponding market_inputs row at all. Gland (ANDA 219629) holds the final-approved, NDC-marketed generic for this strength. Sun's own ANDA (219547) covers the 600 mcg/10 mL strength specifically, not this 12 mcg/2 mL one -- no Sun launch or revenue found for this strength.",
    },
    {
        "piv_row_id": "Selenious Acid|Intravenous Solution|600 mcg/10 mL|209379|Selenious Acid",
        "docket_id": "68948308",
        "row_type": "PAST_LIGHT", "drug_name": "Selenious Acid", "rld_name": "Selenious Acid",
        "nda_number": "209379", "value_group": "PAST", "confidence": "POSSIBLE",
        "applicant_full_name": "American Regent Inc",
        "brand_us_sales_usd": "", "brand_global_sales_usd": "", "sales_year": "",
        "sales_source_url": "", "sales_source_type": "", "sales_note": "",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "", "expected_sharers_note": "",
        "expected_launch_date": "", "launch_date_basis": "", "launch_date_source_url": "",
        "litigation_status": "", "litigation_status_source_url": "",
        "exclusivity_status": "LIKELY_SHARED_FIRST", "zero_value_flag": "", "zero_value_reason": "",
        "generic_launch_date": "2025-07-08",
        "generic_launch_date_source_url": "Drugs@FDA Submissions.txt (ANDA 219629, Gland, AP 2025-07-08) + NDC Directory product.txt (STARTMARKETINGDATE 20250708, labeler Gland Pharma Limited) -- added 2026-11-29 (this row previously had no market_inputs entry at all) via src/17_recheck_past_classification.py.",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "NEW ROW 2026-11-29 -- previously missing from market_inputs entirely. Sun's own ANDA 219547 (EQ 600MCG SELENIUM/10ML) has a final AP approval (2025-02-20) but, per the authoritative recheck, NO NDC Directory marketing-start date -- i.e. Sun has NOT actually launched this product yet, despite being approved, and despite the earlier research's LIKELY_SHARED_FIRST competitive_status claim (about approval timing relative to Fresenius Kabi, not actual launch). Gland (ANDA 219629) is the only company confirmed to have both final approval AND a marketing-start date for this strength. No Sun revenue to report (no Sun launch confirmed).",
    },
    {
        "piv_row_id": "Sugammadex Sodium|Injection|200 mg/2 mL and 500 mg/5 mL|22225|Bridion",
        "docket_id": "16988487",
        "row_type": "PAST_LIGHT", "drug_name": "Sugammadex Sodium", "rld_name": "Bridion",
        "nda_number": "22225", "value_group": "PAST", "confidence": "POSSIBLE",
        "applicant_full_name": "Merck Sharp and Dohme LLC a sub of Merck and Co Inc",
        "brand_us_sales_usd": "1401000000", "brand_global_sales_usd": "1841000000", "sales_year": "2025",
        "sales_source_url": "https://www.merck.com/wp-content/uploads/sites/124/2026/02/MRK-12.31.2025-10K-FINAL.pdf",
        "sales_source_type": "company_10k",
        "sales_note": "Merck FY2025 10-K: Bridion US sales $1,401M (2025), worldwide $1,841M (+4% vs $1,764M in 2024, 'higher demand and net pricing in the U.S.'). Genuine US-specific figure, added 2026-11-29 for Phase 5's IN_PROGRESS valuation of Sun's own remaining exclusivity-like window (18_valuation.py) -- not used for the PAST classification itself, which was already settled by src/17_recheck_past_classification.py.",
        "authorized_generic": "NO", "authorized_generic_source_url": AG_LIST_URL,
        "expected_sharers": "14", "expected_sharers_note": "Matches PIV list num_andas_submitted=14. (Drugs@FDA Products.txt directly shows more competing ANDAs than this by now -- 21, per src/17_recheck_past_classification.py's authoritative recheck -- since the PIV list's count reflects submissions as of whenever FDA last updated that entry; 14 is used here for methodological consistency with every other row's expected_sharers, which is always the PIV list's num_andas_submitted, not a separate live Drugs@FDA recount.)",
        "expected_launch_date": "", "launch_date_basis": "", "launch_date_source_url": "",
        "litigation_status": "", "litigation_status_source_url": "",
        "exclusivity_status": "EXTINGUISHED;ELIGIBLE", "zero_value_flag": "YES",
        "zero_value_reason": "A tentative 2023 first-approval's exclusivity was later EXTINGUISHED (forfeited, per PIV list decision_posting_date 2026-04-13) -- roughly a dozen companies entered simultaneously on 2026-07-28 without exclusivity protection for anyone.",
        "generic_launch_date": "2026-07-28",
        "generic_launch_date_source_url": "Drugs@FDA Submissions.txt + NDC Directory product.txt, reconfirmed 2026-11-29 via src/17_recheck_past_classification.py: 14 of 21 competing ANDAs qualify as final-approved AND NDC-marketed, nearly all dated 2026-07-28 (Mylan 213915, Dr. Reddy's 214236, B. Braun 214279, Zydus 214290, Zenara 214306, Sandoz 214311, Sun Pharm 214319, Aspiro 214337, Lupin 214338, Gland 214364, MSN 214368, Tamarang 215260, Qilu 215575, Shandong 215701, Hikma 218727, Steriscience 218814, Fresenius Kabi 219448).",
        "sun_reported_revenue_usd": "", "sun_reported_revenue_source_url": "",
        "notes": "CORRECTED AGAIN 2026-11-29 (authoritative recheck): Sun Pharma itself DOES hold a final-approved, NDC-marketed sugammadex ANDA -- 214319 (SponsorName 'SUN PHARM INDS INC' in Applications.txt, labeler 'Sun Pharmaceutical Industries, Inc.' in the NDC Directory, STARTMARKETINGDATE 20260728) -- independently verified against the two authoritative files, not a web search summary. This is a REAL, DIFFERENT ANDA from the one previously flagged as a search-engine hallucination (219677, which really is Sun's unrelated Lamotrigine ODT) -- the earlier dismissal was correct about 219677 specifically but should not have been read as 'Sun has no sugammadex approval at all.' Sun entered simultaneously with roughly a dozen other companies on the day exclusivity was extinguished, not as a distinguished first mover. No Sun-specific revenue figure found (product launched too recently, mid-2026, for any annual disclosure yet).",
    },
]


def main() -> int:
    logger = setup_logging(STAGE)

    with open(DATA_FINAL / "ftf_links.csv", newline="", encoding="utf-8") as f:
        ftf_links = list(csv.DictReader(f))
    ftf_keys = [(r["piv_row_id"], r["docket_id"]) for r in ftf_links if r["company"] == "Sun Pharma"]
    row_keys = [(r["piv_row_id"], r["docket_id"]) for r in ROWS]

    missing_from_market_inputs = [k for k in ftf_keys if k not in row_keys]
    extra_in_market_inputs = [k for k in row_keys if k not in ftf_keys]
    if missing_from_market_inputs:
        logger.error(
            "%d ftf_links.csv row(s) have no matching market_inputs ROWS entry: %s",
            len(missing_from_market_inputs), missing_from_market_inputs,
        )
    if extra_in_market_inputs:
        logger.error(
            "%d market_inputs ROWS entry/entries have no matching ftf_links.csv row: %s",
            len(extra_in_market_inputs), extra_in_market_inputs,
        )
    if missing_from_market_inputs or extra_in_market_inputs:
        logger.error("Row identities do not match ftf_links.csv -- aborting write, fix ROWS above first")
        return 1

    out_path = DATA_FINAL / "market_inputs_sun_pharma.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for row in ROWS:
            writer.writerow({k: row.get(k, "") for k in FIELDNAMES})
    tmp_path.replace(out_path)

    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "market_inputs_sun_pharma"
    ws.append(FIELDNAMES)
    for row in ROWS:
        ws.append([row.get(k, "") for k in FIELDNAMES])
    xlsx_path = OUTPUTS / "market_inputs_sun_pharma.xlsx"
    xlsx_tmp = xlsx_path.with_name(xlsx_path.stem + ".tmp.xlsx")
    wb.save(xlsx_tmp)
    if not validate_xlsx(xlsx_tmp, logger):
        logger.error("xlsx validation failed for %s -- not replacing existing file", xlsx_path)
        xlsx_tmp.unlink()
        return 1
    xlsx_tmp.replace(xlsx_path)
    logger.info("Wrote %d plain-value rows to %s", len(ROWS), xlsx_path)

    full_count = sum(1 for r in ROWS if r["row_type"] == "FULL")
    past_count = sum(1 for r in ROWS if r["row_type"] == "PAST_LIGHT")
    logger.info(
        "%s complete: %d rows written to %s (%d FULL, %d PAST_LIGHT), exactly matching ftf_links.csv's %d Sun Pharma rows",
        STAGE, len(ROWS), out_path, full_count, past_count, len(ftf_keys),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
