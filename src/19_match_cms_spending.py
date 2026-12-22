"""
Phase 4 extension: match market_inputs_sun_pharma.csv rows to CMS Medicare
Part D / Part B Spending by Drug data, as an independent, government-source
cross-check on (and floor for) company-reported US sales figures -- never a
substitute for them (brand_us_sales_usd is never overwritten).

Source: the user's own download of CMS's public "Drug Spending Dashboards"
(data.cms.gov), placed directly in data/raw/cms/. Five distinct datasets are
present (two of the seven CSV files are exact byte-for-byte duplicates of
two others under different filenames -- recorded, not deleted):

  - Medicare Part D Spending by Drug, ANNUAL (Data Year 2024 / Release Year
    2026): data/raw/cms/Medicare_PartD_Spending_by_Drug_Annual_DY2024.csv
    (identical to CMS_Drug_Spending/2_Medicare_Part_D_Annual/
    DSD_PTD_RY26_P04_V10_DY24_BGM.csv -- same SHA-256). Wide format,
    Tot_Spndng_2020 .. Tot_Spndng_2024 columns.
  - Medicare Part D Spending by Drug, QUARTERLY (through Q2 2026):
    data/raw/cms/Medicare_PartD_Spending_by_Drug_Quarterly_Q2_2026.csv
    (identical to data/raw/cms/QDD_PTD_RQ2604_P01_V10_DQT2602_20261104_0.csv
    -- same SHA-256, both sit directly in data/raw/cms/, not inside the
    CMS_Drug_Spending/1_Medicare_Part_D_Quarterly/ subfolder, which holds
    only its PDFs). Long format, one row per (brand, generic, manufacturer,
    Year-tag) -- Year tags are "2025 (Q1-Q4)" (a full year, MORE RECENT
    than the Annual file's 2024) and "2026 (Q1-Q2)" (a partial half-year,
    not used as a "latest year" total since it would understate annual
    spending).
  - Medicare Part B Spending by Drug, QUARTERLY: CMS_Drug_Spending/
    3_Medicare_Part_B_Quarterly/qddptb_r2604_p06_v10_dqt2602_261118.csv.
    Long format, keyed by (brand, generic, HCPCS code, Year-tag) -- no
    manufacturer/Overall column at all (Part B has no NDC-manufacturer
    breakdown).
  - Medicare Part B Spending by Drug, ANNUAL: CMS_Drug_Spending/
    4_Medicare_Part_B_Annual/DSD_PTB_RY26_P06_V10_DYT24_HCPCS- 260602.csv.
    Wide format, Tot_Spndng_2020..2024, keyed by (HCPCS, brand, generic).
  - Medicaid Spending by Drug, ANNUAL: CMS_Drug_Spending/5_Medicaid_Annual/
    DSD_MCD_RY26_P06_V20_D24_BGM.csv. Present and sidecar-recorded, but NOT
    used for matching -- the instruction names only Part D and Part B.

CRITICAL row-selection rule, confirmed empirically against real rows before
writing any matching logic (not assumed from memory): CMS's `Brnd_Name`
column holds the TRUE BRAND name for a brand-name product (e.g. "Xifaxan"),
but for a drug with generic competition, the GENERIC's own aggregate also
appears as its OWN `Brnd_Name` row -- literally named after the active
ingredient with a trailing asterisk (e.g. "Levothyroxine Sodium*"), with
`Tot_Mftr` equal to the number of generic manufacturers and `Mftr_Name`
"Overall" summing ACROSS THOSE GENERIC MANUFACTURERS. Searching by the
ingredient name instead of the real trade name would silently return this
generic aggregate and misreport it as "the brand figure" -- exactly the
trap the instruction warns about ("that one includes generics"). This
script ONLY searches `Brnd_Name` for the drug's actual trade name
(`rld_name` in market_inputs), and within that, selects the `Mftr_Name`
== "Overall" row for that specific (Brnd_Name, Gnrc_Name) pair -- which
correctly sums the TRUE BRAND's own total across however many
labelers/manufacturers sell it under that same brand name (usually 1, but
not assumed to always be 1).

Usage:
    python src/19_match_cms_spending.py
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import sys
from pathlib import Path

from common import DATA_FINAL, DATA_RAW, OUTPUTS, atomic_write_json, setup_logging, validate_xlsx

STAGE = "19_match_cms_spending"
CMS_DIR = DATA_RAW / "cms"

# --- Dataset inventory -------------------------------------------------

DATASETS = {
    "part_d_annual": {
        "path": CMS_DIR / "Medicare_PartD_Spending_by_Drug_Annual_DY2024.csv",
        "dataset_name": "Medicare Part D Spending by Drug (Annual)",
        "source_page": "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-d-spending-by-drug",
        "format": "wide", "data_years": list(range(2020, 2025)), "release_year": "RY2026",
    },
    "part_d_quarterly": {
        "path": CMS_DIR / "Medicare_PartD_Spending_by_Drug_Quarterly_Q2_2026.csv",
        "dataset_name": "Medicare Part D Spending by Drug (Quarterly)",
        "source_page": "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-d-spending-by-drug",
        "format": "long", "data_years": ["2025 (Q1-Q4)", "2026 (Q1-Q2)"], "release_year": "RQ2026Q04",
        "full_year_tag": "2025 (Q1-Q4)",
    },
    "part_b_quarterly": {
        "path": CMS_DIR / "CMS_Drug_Spending" / "3_Medicare_Part_B_Quarterly" / "qddptb_r2604_p06_v10_dqt2602_261118.csv",
        "dataset_name": "Medicare Part B Spending by Drug (Quarterly)",
        "source_page": "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-b-spending-by-drug",
        "format": "long_no_mftr", "data_years": ["2025 (Q1-Q4)", "2026 (Q1-Q2)"], "release_year": "RQ2026Q04",
        "full_year_tag": "2025 (Q1-Q4)",
    },
    "part_b_annual": {
        "path": CMS_DIR / "CMS_Drug_Spending" / "4_Medicare_Part_B_Annual" / "DSD_PTB_RY26_P06_V10_DYT24_HCPCS- 260602.csv",
        "dataset_name": "Medicare Part B Spending by Drug (Annual)",
        "source_page": "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-b-spending-by-drug",
        "format": "wide_no_mftr", "data_years": list(range(2020, 2025)), "release_year": "RY2026",
    },
    "medicaid_annual": {
        "path": CMS_DIR / "CMS_Drug_Spending" / "5_Medicaid_Annual" / "DSD_MCD_RY26_P06_V20_D24_BGM.csv",
        "dataset_name": "Medicaid Spending by Drug (Annual)",
        "source_page": "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicaid-spending-by-drug",
        "format": "wide", "data_years": list(range(2020, 2025)), "release_year": "RY2026",
    },
}

# Duplicate-content files kept alongside the canonical ones above -- still
# sidecar'd (every physical file gets one), never deleted, never used for
# parsing (parsing always reads the canonical path in DATASETS above).
DUPLICATE_FILES = [
    CMS_DIR / "QDD_PTD_RQ2604_P01_V10_DQT2602_20261104_0.csv",  # == part_d_quarterly
    CMS_DIR / "CMS_Drug_Spending" / "2_Medicare_Part_D_Annual" / "DSD_PTD_RY26_P04_V10_DY24_BGM.csv",  # == part_d_annual
]

# --- Per-drug: which Part applies, and why (clinical administration route,
# not guessed -- each is a real, checkable fact about how the product is
# typically administered/billed) --------------------------------------
PART_CLASSIFICATION = {
    "Trijardy XR": ("part_d", "oral extended-release tablet, retail pharmacy"),
    "Nourianz": ("part_d", "oral tablet, retail pharmacy"),
    "Kalydeco": ("part_d", "oral tablet, retail pharmacy"),
    "Lorbrena": ("part_d", "oral tablet, retail pharmacy"),
    "Zejula": ("part_d", "oral capsule, retail pharmacy"),
    "Xifaxan": ("part_d", "oral tablet, retail pharmacy"),
    "Evrysdi": ("part_d", "oral solution, retail pharmacy/home-dispensed"),
    "Selenious Acid": ("part_b", "IV trace-element additive, hospital/infusion-center administered"),
    "Ozempic": ("part_d", "patient self-administered subcutaneous injection pen, like insulin"),
    "Aklief": ("part_d", "topical cream, retail pharmacy"),
    "Erivedge": ("part_d", "oral capsule, retail pharmacy"),
    "Glyxambi": ("part_d", "oral tablet, retail pharmacy"),
    "Jardiance": ("part_d", "oral tablet, retail pharmacy"),
    "Ibrance": ("part_d", "oral capsule, retail pharmacy"),
    "Gilotrif": ("part_d", "oral tablet, retail pharmacy"),
    "Veletri": ("part_d", "CORRECTED after checking the data directly: assumed Part B (DME home-infusion) a priori, but 'Veletri'/'Epoprostenol Sodium' rows exist only in the Part D files (Annual and Quarterly), not Part B Annual/Quarterly at all -- followed the data, not the initial clinical assumption"),
    "Midazolam in 0.9% Sodium Chloride": ("part_b", "IV injection, hospital/physician-administered (procedural sedation)"),
    "Bridion": ("part_b", "IV injection, administered during surgery by anesthesia staff"),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sidecars(logger) -> None:
    all_files = [d["path"] for d in DATASETS.values()] + DUPLICATE_FILES
    for path in all_files:
        if not path.exists():
            logger.error("Expected CMS file missing: %s", path)
            continue
        sidecar_path = path.with_suffix(path.suffix + ".meta.json")
        matching = [name for name, d in DATASETS.items() if d["path"] == path]
        dataset_info = DATASETS[matching[0]] if matching else None
        evidence = {
            "original_path": str(path),
            "sha256": sha256_file(path),
            "file_size_bytes": path.stat().st_size,
            "source": "US government public records (data.cms.gov) -- Medicare & Medicaid Spending by Drug Dashboards",
            "source_page": dataset_info["source_page"] if dataset_info else "https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug",
            "dataset_name": dataset_info["dataset_name"] if dataset_info else "duplicate of a canonical dataset file (same SHA-256), see note",
            "data_years_covered": dataset_info["data_years"] if dataset_info else None,
            "release_year": dataset_info.get("release_year") if dataset_info else None,
            "note": "Not committed to git -- data/raw/ is gitignored; raw CMS files are never uploaded to GitHub." + (
                "" if dataset_info else " This file is a byte-for-byte duplicate (verified by SHA-256) of one of the canonical dataset files listed elsewhere in this directory; kept as the user downloaded it, not deleted."
            ),
            "recorded_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        atomic_write_json(sidecar_path, evidence)
        logger.info("Sidecar written: %s (sha256=%s, %d bytes)", sidecar_path.name, evidence["sha256"][:12], evidence["file_size_bytes"])


def load_wide(path: Path, years: list[int]) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_long(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def find_brand_rows(rows: list[dict], brand_name: str) -> list[dict]:
    brand_upper = brand_name.strip().upper()
    return [r for r in rows if r.get("Brnd_Name", "").strip().upper() == brand_upper]


def match_wide_with_mftr(rows: list[dict], brand_name: str, latest_year: int, dataset_name: str) -> dict:
    matches = find_brand_rows(rows, brand_name)
    if not matches:
        return {"found": False, "note": f"No row with Brnd_Name == {brand_name!r} in {dataset_name}"}
    generics = sorted(set(r["Gnrc_Name"] for r in matches))
    if len(generics) > 1:
        return {"found": False, "ambiguous": True, "note": f"Brand {brand_name!r} matches {len(generics)} distinct Gnrc_Name values in {dataset_name}: {generics} -- not guessing which"}
    overall_rows = [r for r in matches if r.get("Mftr_Name", "").strip().upper() == "OVERALL"]
    if not overall_rows:
        return {"found": False, "note": f"Brand {brand_name!r} found in {dataset_name} but no Mftr_Name=='Overall' row"}
    row = overall_rows[0]
    spend_col = f"Tot_Spndng_{latest_year}"
    spend = row.get(spend_col, "")
    if not spend:
        return {"found": False, "note": f"Brand {brand_name!r} found but {spend_col} is blank in {dataset_name}"}
    return {
        "found": True, "spending_usd": float(spend), "year": str(latest_year),
        "matched_brand": row["Brnd_Name"], "matched_generic": row["Gnrc_Name"],
        "dataset": dataset_name,
    }


def match_long_with_mftr(rows: list[dict], brand_name: str, year_tag: str, dataset_name: str) -> dict:
    matches = [r for r in find_brand_rows(rows, brand_name) if r.get("Year") == year_tag]
    if not matches:
        return {"found": False, "note": f"No row with Brnd_Name == {brand_name!r} and Year == {year_tag!r} in {dataset_name}"}
    generics = sorted(set(r["Gnrc_Name"] for r in matches))
    if len(generics) > 1:
        return {"found": False, "ambiguous": True, "note": f"Brand {brand_name!r} matches {len(generics)} distinct Gnrc_Name values in {dataset_name} for {year_tag}: {generics} -- not guessing which"}
    overall_rows = [r for r in matches if r.get("Mftr_Name", "").strip().upper() == "OVERALL"]
    if not overall_rows:
        return {"found": False, "note": f"Brand {brand_name!r} found in {dataset_name} for {year_tag} but no Mftr_Name=='Overall' row"}
    row = overall_rows[0]
    spend = row.get("Tot_Spndng", "")
    if not spend:
        return {"found": False, "note": f"Brand {brand_name!r} found but Tot_Spndng is blank in {dataset_name}"}
    return {
        "found": True, "spending_usd": float(spend), "year": year_tag,
        "matched_brand": row["Brnd_Name"], "matched_generic": row["Gnrc_Name"],
        "dataset": dataset_name,
    }


def match_wide_no_mftr(rows: list[dict], brand_name: str, latest_year: int, dataset_name: str) -> dict:
    matches = find_brand_rows(rows, brand_name)
    if not matches:
        return {"found": False, "note": f"No row with Brnd_Name == {brand_name!r} in {dataset_name}"}
    generics = sorted(set(r["Gnrc_Name"] for r in matches))
    spend_col = f"Tot_Spndng_{latest_year}"
    total = 0.0
    any_value = False
    hcpcs_codes = sorted(set(r.get("HCPCS_Cd", "") for r in matches))
    for r in matches:
        v = r.get(spend_col, "")
        if v:
            total += float(v)
            any_value = True
    if not any_value:
        return {"found": False, "note": f"Brand {brand_name!r} found in {dataset_name} but {spend_col} is blank for all its HCPCS rows ({hcpcs_codes})"}
    return {
        "found": True, "spending_usd": total, "year": str(latest_year),
        "matched_brand": matches[0]["Brnd_Name"], "matched_generic": "|".join(generics),
        "dataset": dataset_name + f" (summed across HCPCS codes {hcpcs_codes})" if len(hcpcs_codes) > 1 else dataset_name,
    }


def match_long_no_mftr(rows: list[dict], brand_name: str, year_tag: str, dataset_name: str) -> dict:
    matches = [r for r in find_brand_rows(rows, brand_name) if r.get("Year") == year_tag]
    if not matches:
        return {"found": False, "note": f"No row with Brnd_Name == {brand_name!r} and Year == {year_tag!r} in {dataset_name}"}
    generics = sorted(set(r["Gnrc_Name"] for r in matches))
    hcpcs_codes = sorted(set(r.get("HCPCS_Cd", "") for r in matches))
    total = sum(float(r["Tot_Spndng"]) for r in matches if r.get("Tot_Spndng"))
    return {
        "found": True, "spending_usd": total, "year": year_tag,
        "matched_brand": matches[0]["Brnd_Name"], "matched_generic": "|".join(generics),
        "dataset": dataset_name + (f" (summed across HCPCS codes {hcpcs_codes})" if len(hcpcs_codes) > 1 else ""),
    }


def match_brand(brand_name: str, part: str, loaded: dict, logger) -> dict:
    """part is 'part_d' or 'part_b'. Tries the QUARTERLY file first (more
    recent full year, 2025, vs the Annual file's 2024) and falls back to
    Annual if not found there."""
    if part == "part_d":
        result = match_long_with_mftr(
            loaded["part_d_quarterly"], brand_name, DATASETS["part_d_quarterly"]["full_year_tag"],
            DATASETS["part_d_quarterly"]["dataset_name"],
        )
        if result["found"]:
            return result
        logger.info("%s: not found/usable in Part D Quarterly (%s) -- trying Part D Annual", brand_name, result.get("note"))
        return match_wide_with_mftr(loaded["part_d_annual"], brand_name, 2024, DATASETS["part_d_annual"]["dataset_name"])
    else:
        result = match_long_no_mftr(
            loaded["part_b_quarterly"], brand_name, DATASETS["part_b_quarterly"]["full_year_tag"],
            DATASETS["part_b_quarterly"]["dataset_name"],
        )
        if result["found"]:
            return result
        logger.info("%s: not found/usable in Part B Quarterly (%s) -- trying Part B Annual", brand_name, result.get("note"))
        return match_wide_no_mftr(loaded["part_b_annual"], brand_name, 2024, DATASETS["part_b_annual"]["dataset_name"])


def main() -> int:
    logger = setup_logging(STAGE)

    missing = [name for name, d in DATASETS.items() if not d["path"].exists()]
    if missing:
        logger.error("Missing expected CMS dataset file(s): %s", [str(DATASETS[m]["path"]) for m in missing])
        return 1

    write_sidecars(logger)

    logger.info("Loading CMS datasets...")
    loaded = {
        "part_d_quarterly": load_long(DATASETS["part_d_quarterly"]["path"]),
        "part_d_annual": load_wide(DATASETS["part_d_annual"]["path"], DATASETS["part_d_annual"]["data_years"]),
        "part_b_quarterly": load_long(DATASETS["part_b_quarterly"]["path"]),
        "part_b_annual": load_wide(DATASETS["part_b_annual"]["path"], DATASETS["part_b_annual"]["data_years"]),
        "medicaid_annual": load_wide(DATASETS["medicaid_annual"]["path"], DATASETS["medicaid_annual"]["data_years"]),
    }
    logger.info("Loaded: %s", {k: len(v) for k, v in loaded.items()})

    with open(DATA_FINAL / "market_inputs_sun_pharma.csv", newline="", encoding="utf-8") as f:
        market_rows = list(csv.DictReader(f))
        fieldnames = list(market_rows[0].keys())

    new_cols = ["cms_spending_usd", "cms_year", "cms_dataset", "cms_match_note"]
    for c in new_cols:
        if c not in fieldnames:
            fieldnames.append(c)

    match_results = []
    not_found = []
    for row in market_rows:
        brand = row["rld_name"].strip()
        classification = PART_CLASSIFICATION.get(brand)
        if classification is None:
            row["cms_spending_usd"] = ""
            row["cms_year"] = ""
            row["cms_dataset"] = ""
            row["cms_match_note"] = f"No Part D/B classification rule defined for brand {brand!r} -- not matched"
            not_found.append((brand, row["cms_match_note"]))
            continue
        part, reason = classification
        result = match_brand(brand, part, loaded, logger)
        if result.get("found"):
            row["cms_spending_usd"] = round(result["spending_usd"], 2)
            row["cms_year"] = result["year"]
            row["cms_dataset"] = result["dataset"]
            row["cms_match_note"] = (
                f"Matched Brnd_Name={result['matched_brand']!r}, Gnrc_Name={result['matched_generic']!r} "
                f"(classified {part.replace('_', ' ').upper()}: {reason})"
            )
            match_results.append({
                "brand": brand, "drug_name": row["drug_name"], "part": part,
                "spending_usd": result["spending_usd"], "year": result["year"], "dataset": result["dataset"],
                "brand_us_sales_usd": row.get("brand_us_sales_usd", ""),
            })
        else:
            note = result.get("note", "not found")
            row["cms_spending_usd"] = ""
            row["cms_year"] = ""
            row["cms_dataset"] = ""
            medicaid_hits = find_brand_rows(loaded["medicaid_annual"], brand)
            medicaid_note = ""
            if medicaid_hits:
                medicaid_note = (
                    f" (NOTE, not used -- instruction scopes this to Part D/Part B only: {brand!r} DOES appear in "
                    f"Medicaid Spending by Drug as Gnrc_Name={sorted(set(r['Gnrc_Name'] for r in medicaid_hits))!r})"
                )
            row["cms_match_note"] = f"NOT FOUND ({part.replace('_', ' ').upper()}): {note}{medicaid_note}"
            not_found.append((brand, row["cms_match_note"]))

    out_path = DATA_FINAL / "market_inputs_sun_pharma.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in market_rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    tmp_path.replace(out_path)
    logger.info("Updated %s with %d new columns", out_path, len(new_cols))

    # --- xlsx re-export (plain values only) ---
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "market_inputs_sun_pharma"
    ws.append(fieldnames)
    for row in market_rows:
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

    # --- Ratio table: rows with BOTH a company US figure and a CMS figure ---
    ratio_rows = []
    for row in market_rows:
        if row.get("brand_us_sales_usd") and row.get("cms_spending_usd"):
            company = float(row["brand_us_sales_usd"])
            cms = float(row["cms_spending_usd"])
            ratio_rows.append({
                "drug_name": row["drug_name"], "rld_name": row["rld_name"],
                "company_us_sales_usd": company, "cms_spending_usd": cms,
                "cms_year": row["cms_year"], "cms_dataset": row["cms_dataset"],
                "ratio_cms_over_company": round(cms / company, 4),
            })

    ratio_path = DATA_FINAL / "cms_vs_company_ratio_sun_pharma.csv"
    tmp_ratio = ratio_path.with_suffix(ratio_path.suffix + ".tmp")
    with open(tmp_ratio, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["drug_name", "rld_name", "company_us_sales_usd", "cms_spending_usd", "cms_year", "cms_dataset", "ratio_cms_over_company"])
        writer.writeheader()
        writer.writerows(ratio_rows)
    tmp_ratio.replace(ratio_path)
    logger.info("Wrote ratio table to %s (%d rows)", ratio_path, len(ratio_rows))

    logger.info("=== MATCHES (%d) ===", len(match_results))
    for m in match_results:
        logger.info("  %s (%s): $%.2f in %s [%s]", m["brand"], m["drug_name"], m["spending_usd"], m["year"], m["dataset"])
    logger.info("=== NOT FOUND / AMBIGUOUS (%d) ===", len(not_found))
    for brand, note in not_found:
        logger.info("  %s: %s", brand, note)
    logger.info("=== RATIO TABLE ===")
    for r in ratio_rows:
        logger.info("  %s: CMS $%.0fM / Company $%.0fM = %.3fx", r["rld_name"], r["cms_spending_usd"] / 1e6, r["company_us_sales_usd"] / 1e6, r["ratio_cms_over_company"])

    return 0


if __name__ == "__main__":
    sys.exit(main())
