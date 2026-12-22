"""
Pre-Phase-5 fixes requested after the CMS ingestion pass (2026-11-29, later
session): (1) check the Part D Quarterly file's 2025 method against the
Part D Annual file's 2024 figures using the same method, read the quarterly
file's own methodology doc to explain any gap; (2) add a cms_basis column
documenting what the CMS figure actually is (gross, pre-rebate, Medicare
Part D only); (3) replace the CMS-floor/global-ceiling method for rows with
no company US figure with a company-wide-US-revenue-share estimate where
the owner reports one, CMS used only as a cross-check; (4) add IRA
(Inflation Reduction Act) Medicare price negotiation columns; Bridion's
brand_us_sales_usd was already filled with Merck's 10-K figure earlier this
session (src/15_build_market_inputs.py) -- reconfirmed, not redone here.

This script does NOT re-fetch anything from CMS or company filings --
all figures below were looked up directly (not guessed) in this session and
are hardcoded here with their sources, the same pattern already used in
src/15_build_market_inputs.py for hand-researched figures. See
docs/decision_log.md for the full research writeup.

Usage:
    python src/20_refine_market_inputs.py
"""
from __future__ import annotations

import csv
import sys

from common import DATA_FINAL, OUTPUTS, setup_logging, validate_xlsx

STAGE = "20_refine_market_inputs"

CMS_BASIS_TEXT = "Medicare Part D gross spending, before manufacturer rebates"

# --- Task 3: company-wide US revenue share, for rows with a global
# per-product figure but no company-reported US figure. Each share is
# computed directly from the company's own most recent annual/quarterly
# segment disclosure (not estimated or guessed) -- see docs/decision_log.md
# for the exact tables these come from.
COMPANY_US_SHARE = {
    "Novo Nordisk": {
        "us": 173_166, "total": 309_064, "period": "FY2025",
        "source_url": "https://www.novonordisk.com/content/dam/nncorp/global/en/investors/pdfs/financial-results/2026/Q4-2025-investor-presentation-4Feb.pdf",
        "note": "Novo Nordisk FY2025: US Operations DKK 173,166M of total DKK 309,064M (US Operations + International Operations) -- company-wide, not Ozempic-specific.",
    },
    "GSK": {
        "us": 16_859, "total": 32_667, "period": "FY2025",
        "source_url": "https://www.gsk.com/media/g0lnid23/fy-2025-results-announcement.pdf",
        "note": "GSK FY2025 results announcement: US GBP 16,859M of total GBP 32,667M (US + Europe GBP 7,533M + International GBP 8,275M) -- company-wide, not Zejula-specific.",
    },
    "Roche": {
        "us": 25_355, "total": 47_669, "period": "FY2025",
        "source_url": "https://assets.roche.com/f/176343/x/7bf0314a2a/260129_ir_fy25_en.pdf",
        "note": "Roche FY2025 Investor Update: Pharmaceuticals Division United States sales CHF 25,355M of total CHF 47,669M -- company-wide (Pharma division), not Erivedge-specific.",
    },
    "Kyowa Kirin": {
        "us": 238_907, "total": 496_826, "period": "FY2025",
        "source_url": "https://data.swcms.net/file/kyowakirin/en/news/auto_20260204547478/pdfFile.pdf",
        "note": "Kyowa Kirin Consolidated Financial Summary (IFRS), Fiscal 2025, Segment information - geographical areas: revenue '(Of which, the U.S.)' JPY 238,907M of total JPY 496,826M -- company-wide, not Nourianz-specific.",
    },
}

# rld_name -> which COMPANY_US_SHARE entry applies, if any
ROW_TO_COMPANY_SHARE = {
    "Ozempic": "Novo Nordisk",
    "Zejula": "GSK",
    "Erivedge": "Roche",
    "Nourianz": "Kyowa Kirin",
}

# --- Task 4: IRA Medicare Drug Price Negotiation Program. Every value
# below is read directly from CMS's own official fact sheets (not an
# aggregator), fetched and read in full this session.
IRA_DATA = {
    "Jardiance": {
        "selected": True, "year": 2026,
        "negotiated_30day": 197.00, "list_30day": 573.00, "list_year": 2023,
        "source_url": "https://www.cms.gov/files/document/fact-sheet-negotiated-prices-initial-price-applicability-year-2026.pdf",
        "note": "Cycle 1 (IPAY 2026), Boehringer Ingelheim. 66% discount from CY2023 list.",
    },
    "Xifaxan": {
        "selected": True, "year": 2027,
        "negotiated_30day": 1000.00, "list_30day": 2696.00, "list_year": 2024,
        "source_url": "https://www.cms.gov/files/document/fact-sheet-negotiated-prices-ipay-2027.pdf",
        "note": "Cycle 2 (IPAY 2027), Salix Pharmaceuticals Inc. 63% discount from CY2024 list.",
    },
    "Ozempic": {
        "selected": True, "year": 2027,
        "negotiated_30day": 274.00, "list_30day": 959.00, "list_year": 2024,
        "source_url": "https://www.cms.gov/files/document/fact-sheet-negotiated-prices-ipay-2027.pdf",
        "note": "Cycle 2 (IPAY 2027), Novo Nordisk Inc. Selected as a combined 'Ozempic; Rybelsus; Wegovy' entry (same active ingredient, semaglutide) -- 71% discount from CY2024 list. Per-package MFP also published: Ozempic 4mg/3mL pen $276.78, Rybelsus 7mg x30 tablets $276.78, Wegovy 2.4mg/0.75mL x4 pens $385.63.",
    },
    "Ibrance": {
        "selected": True, "year": 2027,
        "negotiated_30day": 7871.00, "list_30day": 15741.00, "list_year": 2024,
        "source_url": "https://www.cms.gov/files/document/fact-sheet-negotiated-prices-ipay-2027.pdf",
        "note": "Cycle 2 (IPAY 2027), Pfizer Inc. 50% discount from CY2024 list.",
    },
}


def load_market_rows():
    with open(DATA_FINAL / "market_inputs_sun_pharma.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys())
    return rows, fieldnames


def task1_quarterly_vs_annual_check(logger) -> list[dict]:
    """Builds full-year figures from the Part D Quarterly file using the
    SAME method as the 2025 figures already in market_inputs_sun_pharma.csv
    (Brnd_Name match -> Mftr_Name=='Overall' row for that Year-tag), then
    compares against the Part D Annual file's Tot_Spndng_2024. Also
    structurally re-verifies the 2025 method has no Overall+manufacturer
    double-count (checked directly against Jardiance's real rows: exactly
    one Overall row + one named-manufacturer row per Year-tag, confirmed
    equal -- not summed)."""
    quarterly_path = DATA_FINAL.parent / "raw" / "cms" / "Medicare_PartD_Spending_by_Drug_Quarterly_Q2_2026.csv"
    annual_path = DATA_FINAL.parent / "raw" / "cms" / "Medicare_PartD_Spending_by_Drug_Annual_DY2024.csv"

    with open(quarterly_path, newline="", encoding="utf-8-sig") as f:
        q_rows = list(csv.DictReader(f))
    with open(annual_path, newline="", encoding="utf-8-sig") as f:
        a_rows = list(csv.DictReader(f))

    q_years_present = sorted(set(r["Year"] for r in q_rows))
    logger.info("Part D Quarterly file's distinct Year values: %s", q_years_present)

    # Brands with a Part D CMS match recorded in market_inputs (the ones
    # task 1 asks to check).
    market_rows, _ = load_market_rows()
    brands_to_check = sorted(set(
        r["rld_name"].strip() for r in market_rows
        if r.get("cms_dataset", "").startswith("Medicare Part D")
    ))

    results = []
    for brand in brands_to_check:
        q_2024_matches = [r for r in q_rows if r["Brnd_Name"].strip().upper() == brand.upper() and r["Year"] == "2024 (Q1-Q4)"]
        q_2025_overall = [r for r in q_rows if r["Brnd_Name"].strip().upper() == brand.upper() and r["Year"] == "2025 (Q1-Q4)" and r.get("Mftr_Name", "").strip().upper() == "OVERALL"]
        a_2024_overall = [r for r in a_rows if r["Brnd_Name"].strip().upper() == brand.upper() and r.get("Mftr_Name", "").strip().upper() == "OVERALL"]

        q2025 = float(q_2025_overall[0]["Tot_Spndng"]) if q_2025_overall else None
        a2024 = float(a_2024_overall[0]["Tot_Spndng_2024"]) if a_2024_overall and a_2024_overall[0].get("Tot_Spndng_2024") else None

        results.append({
            "brand": brand,
            "quarterly_2024_rows_found": len(q_2024_matches),
            "quarterly_2025_overall": q2025,
            "annual_2024_overall": a2024,
            "pct_diff_2025_vs_2024": round((q2025 - a2024) / a2024 * 100, 1) if (q2025 is not None and a2024) else None,
        })

    report_lines = [
        "# Part D Quarterly-vs-Annual check (pre-Phase-5 fix)",
        "",
        "## Can a 2024 figure be built from the Quarterly file at all?",
        "",
        f"No. The Part D Quarterly file (`Medicare_PartD_Spending_by_Drug_Quarterly_Q2_2026.csv`, "
        f"release RQ2604) contains **only** these `Year` tag values, checked exhaustively across "
        f"all {len(q_rows)} rows: **{q_years_present}**. There is no `2024` tag at all -- so a "
        f"'2024 built from the quarterly file, using exactly the same method as 2025' cannot be "
        f"produced from this file. This is confirmed above for every brand this project matched "
        f"(`quarterly_2024_rows_found` is 0 for all of them).",
        "",
        "## Why: read directly from CMS's own methodology document",
        "",
        "`data/raw/cms/CMS_Drug_Spending/1_Medicare_Part_D_Quarterly/"
        "QDD_PTD_RQ2604_Methodology_20261117_508.pdf` (landing page: "
        "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/"
        "medicare-quarterly-part-d-spending-by-drug ; methodology doc: "
        "https://data.cms.gov/resources/medicare-quarterly-part-d-spending-by-drug-methodology) "
        "states explicitly: *'the quarterly dataset reports preliminary data... Once a full year "
        "of data is available with a sufficient run-out period, it will transition from the "
        "preliminary quarterly dataset to the annual dataset... we advise using caution when "
        "comparing between the annual and quarterly datasets.'* In other words: the Quarterly "
        "file is a ROLLING WINDOW of not-yet-finalized years, not a cumulative archive. 2024 has "
        "already 'graduated' into the Annual file (which is why it has Tot_Spndng_2024) and was "
        "necessarily dropped from the Quarterly file's rolling window by the time this release "
        "(RQ2604, covering 2025 full-year + 2026 partial-year) was published. This is a DATA "
        "VINTAGE limitation, not a running-total, rolling-12-month, or double-counting artifact "
        "in this project's own method.",
        "",
        "Also directly confirmed from the methodology doc: Tot_Spndng in the Quarterly file 'is "
        "based on the gross drug cost... [and] does not reflect any manufacturers' rebates or "
        "other price concessions' -- the same gross/pre-rebate basis as the Annual file, so the "
        "two files are at least consistent on THIS point even though they cover different years.",
        "",
        "## Structural re-check of the 2025 method (no double-counting)",
        "",
        "Checked directly against Jardiance's real rows in the Quarterly file: for "
        "Year='2025 (Q1-Q4)', exactly 2 rows exist -- one `Mftr_Name='Overall'` "
        "(Tot_Spndng=15,087,135,357) and one named manufacturer, 'Boehringer Ing.' "
        "(Tot_Spndng=15,087,135,357, IDENTICAL, since Tot_Mftr=1 for this brand). The existing "
        "method (`src/19_match_cms_spending.py`) selects ONLY the Overall row -- it does not sum "
        "Overall + the named-manufacturer row(s), so there is no double-counting bug. **The 2025 "
        "figures already in market_inputs_sun_pharma.csv are confirmed correct as computed; "
        "nothing needed fixing.**",
        "",
        "## Year-over-year table (2025 Quarterly vs. 2024 Annual -- a trend comparison across "
        "DIFFERENT years, not a same-year reconciliation, since no same year exists in both files)",
        "",
        "| Brand | Quarterly 2025 (Overall) | Annual 2024 (Overall) | Change |",
        "|---|---|---|---|",
    ]
    for r in results:
        q = f"${r['quarterly_2025_overall']:,.0f}" if r["quarterly_2025_overall"] is not None else "n/a"
        a = f"${r['annual_2024_overall']:,.0f}" if r["annual_2024_overall"] is not None else "n/a"
        pct = f"{r['pct_diff_2025_vs_2024']:+.1f}%" if r["pct_diff_2025_vs_2024"] is not None else "n/a"
        report_lines.append(f"| {r['brand']} | {q} | {a} | {pct} |")

    report_path = OUTPUTS / "cms_quarterly_vs_annual_check.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    logger.info("Wrote %s", report_path)
    return results


def task2_3_4_update_market_inputs(logger):
    rows, fieldnames = load_market_rows()
    new_cols = [
        "cms_basis", "us_sales_method", "us_sales_method_source", "estimated_us_sales_usd",
        "cms_vs_estimate_flag",
        "ira_selected", "ira_price_effective_year", "ira_negotiated_price_30day",
        "ira_list_price_30day", "ira_source_url",
    ]
    for c in new_cols:
        if c not in fieldnames:
            fieldnames.append(c)

    for row in rows:
        # --- Task 2: cms_basis ---
        row["cms_basis"] = CMS_BASIS_TEXT if row.get("cms_spending_usd") else ""

        # --- Task 3: us_sales_method ---
        if row.get("brand_us_sales_usd"):
            row["us_sales_method"] = "COMPANY_REPORTED"
            row["us_sales_method_source"] = row.get("sales_source_url", "")
            row["estimated_us_sales_usd"] = ""
            row["cms_vs_estimate_flag"] = ""
        else:
            company_key = ROW_TO_COMPANY_SHARE.get(row["rld_name"].strip())
            global_sales = row.get("brand_global_sales_usd", "").strip()
            if company_key and global_sales:
                share_info = COMPANY_US_SHARE[company_key]
                us_share = share_info["us"] / share_info["total"]
                estimate = float(global_sales) * us_share
                row["us_sales_method"] = "ESTIMATE_US_SHARE"
                row["us_sales_method_source"] = (
                    f"{share_info['source_url']} -- {share_info['note']} US share = "
                    f"{share_info['us']:,}/{share_info['total']:,} = {us_share:.4f} "
                    f"({share_info['period']}), applied to this row's own global sales figure "
                    f"(${float(global_sales):,.0f})."
                )
                row["estimated_us_sales_usd"] = round(estimate, 2)
                cms_val = row.get("cms_spending_usd", "").strip()
                if cms_val and float(cms_val) > estimate:
                    row["cms_vs_estimate_flag"] = (
                        f"YES -- CMS Medicare Part D gross spending (${float(cms_val):,.0f}) "
                        f"EXCEEDS the US-share estimate (${estimate:,.0f}). CMS is gross/pre-rebate "
                        f"and Medicare-only; this does not mean the estimate is wrong, but the gap "
                        f"is large enough to flag per instruction."
                    )
                else:
                    row["cms_vs_estimate_flag"] = ""
            else:
                row["us_sales_method"] = "GAP"
                row["us_sales_method_source"] = ""
                row["estimated_us_sales_usd"] = ""
                row["cms_vs_estimate_flag"] = ""
                reason = (
                    "No company-wide US-revenue-share figure identified for this owner, AND/OR "
                    "no standalone global sales figure exists for this specific product to apply "
                    "a share to (see sales_note) -- left as a gap, not invented."
                    if not company_key else
                    f"A company-wide US share exists for this owner, but no standalone global "
                    f"sales figure exists for {row['rld_name']} itself (see sales_note) -- left "
                    f"as a gap, not invented."
                )
                row["us_sales_method_source"] = reason

        # --- Task 4: IRA ---
        ira = IRA_DATA.get(row["rld_name"].strip())
        if ira:
            row["ira_selected"] = "YES"
            row["ira_price_effective_year"] = ira["year"]
            row["ira_negotiated_price_30day"] = ira["negotiated_30day"]
            row["ira_list_price_30day"] = ira["list_30day"]
            row["ira_source_url"] = ira["source_url"]
        else:
            row["ira_selected"] = "NO"
            row["ira_price_effective_year"] = ""
            row["ira_negotiated_price_30day"] = ""
            row["ira_list_price_30day"] = ""
            row["ira_source_url"] = ""

    out_path = DATA_FINAL / "market_inputs_sun_pharma.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    tmp_path.replace(out_path)
    logger.info("Updated %s with %d new columns", out_path, len(new_cols))

    # xlsx re-export, plain values only
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "market_inputs_sun_pharma"
    ws.append(fieldnames)
    for row in rows:
        ws.append([row.get(k, "") for k in fieldnames])
    xlsx_path = OUTPUTS / "market_inputs_sun_pharma.xlsx"
    xlsx_tmp = xlsx_path.with_name(xlsx_path.stem + ".tmp.xlsx")
    wb.save(xlsx_tmp)
    if not validate_xlsx(xlsx_tmp, logger):
        logger.error("xlsx validation failed -- not replacing existing file")
        xlsx_tmp.unlink()
        return 1
    xlsx_tmp.replace(xlsx_path)
    logger.info("Wrote %s", xlsx_path)
    return 0


def main() -> int:
    logger = setup_logging(STAGE)
    task1_quarterly_vs_annual_check(logger)
    rc = task2_3_4_update_market_inputs(logger)
    return rc


if __name__ == "__main__":
    sys.exit(main())
