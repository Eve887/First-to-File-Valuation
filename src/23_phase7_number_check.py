"""
Phase 7, part 1: check every number quoted in docs/report.md against the
actual output files, mechanically (not by eye). Per instruction.

Each CHECKS entry is a (label, claimed_value, actual_value, tolerance)
tuple built directly from the same CSV/xlsx files report.md's numbers were
drawn from -- a hand-maintained correspondence, not a generic text-miner,
because report.md's prose numbers aren't mechanically extractable without
one (a number in a sentence has no fixed format) and a hand-built, visibly
auditable mapping is safer than a regex that could silently miss a claim.
Any number added to report.md later must get a matching entry here, or it
is NOT covered by this check -- enforced only by habit, not code, so this
is noted in the output report.

Usage:
    python src/23_phase7_number_check.py
"""
from __future__ import annotations

import csv
import sys
from collections import Counter

from common import DATA_FINAL, OUTPUTS, setup_logging

STAGE = "23_phase7_number_check"


def load_valuation_results():
    with open(DATA_FINAL / "valuation_results_sun_pharma.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_market_inputs():
    with open(DATA_FINAL / "market_inputs_sun_pharma.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_assumptions():
    out = {}
    with open(DATA_FINAL / "valuation_assumptions.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["name"]] = {"low": float(r["low"]), "base": float(r["base"]), "high": float(r["high"])}
    return out


def load_ftf_links():
    with open(DATA_FINAL / "ftf_links.csv", newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["company"] == "Sun Pharma"]


def load_xlsx_sheet(path, sheet_name):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[sheet_name]
    headers = [c.value for c in ws[1]]
    rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    return rows


def to_f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def build_checks(logger):
    results = []

    def check(label, claimed, actual, tol=0.5, note=""):
        if actual is None:
            results.append((label, claimed, "NOT FOUND", "FAIL (source value not found)", note))
            return
        ok = abs(claimed - actual) <= tol
        results.append((label, claimed, actual, "PASS" if ok else "FAIL", note))

    def check_str(label, claimed, actual, note=""):
        ok = (claimed == actual)
        results.append((label, claimed, actual, "PASS" if ok else "FAIL", note))

    val_rows = load_valuation_results()
    mkt_rows = load_market_inputs()
    assumptions = load_assumptions()
    ftf_links = load_ftf_links()

    countable = [r for r in val_rows if (r.get("value_is_upper_limit") or "NO").strip().upper() != "YES"]
    total_low = sum(to_f(r["value_low_usd"]) or 0 for r in countable)
    total_base = sum(to_f(r["value_base_usd"]) or 0 for r in countable)
    total_high = sum(to_f(r["value_high_usd"]) or 0 for r in countable)
    fx = assumptions["usd_inr_rate"]["base"]
    shares = assumptions["sun_pharma_shares_outstanding"]["base"]
    mkt_val_inr = assumptions["sun_pharma_market_value_inr"]["base"]

    check("Company total low (USD)", 19_067_227, total_low, tol=1)
    check("Company total base (USD)", 53_168_159, total_base, tol=1)
    check("Company total high (USD)", 110_648_592, total_high, tol=1)
    check("Company total low (INR crore)", 177.2, total_low * fx / 1e7, tol=0.1)
    check("Company total base (INR crore)", 494.0, total_base * fx / 1e7, tol=0.1)
    check("Company total high (INR crore)", 1028.1, total_high * fx / 1e7, tol=0.1)
    check("Company total low (INR/share)", 0.74, (total_low * fx) / shares, tol=0.01)
    check("Company total base (INR/share)", 2.06, (total_base * fx) / shares, tol=0.01)
    check("Company total high (INR/share)", 4.28, (total_high * fx) / shares, tol=0.01)
    check("Company total low (% of market value)", 0.039, (total_low * fx) / mkt_val_inr * 100, tol=0.005)
    check("Company total base (% of market value)", 0.108, (total_base * fx) / mkt_val_inr * 100, tol=0.005)
    check("Company total high (% of market value)", 0.226, (total_high * fx) / mkt_val_inr * 100, tol=0.005)

    top5 = {
        "Risdiplam": 14_860_934, "Vismodegib": 13_009_795, "Lorlatinib": 10_818_870,
        "Niraparib Tosylate": 9_754_855, "Istradefylline": 4_723_706,
    }
    by_drug_base = {r["drug_name"]: to_f(r["value_base_usd"]) for r in countable}
    for drug, claimed in top5.items():
        check(f"Top-5 base value: {drug}", claimed, by_drug_base.get(drug), tol=1)

    ozempic = next((r for r in val_rows if r["docket_id"] == "63136014"), None)
    if ozempic:
        check("Ozempic low (USD)", 3_459_758.92, to_f(ozempic["value_low_usd"]), tol=1)
        check("Ozempic base (USD)", 17_395_236.94, to_f(ozempic["value_base_usd"]), tol=1)
        check("Ozempic high (USD)", 95_326_127.27, to_f(ozempic["value_high_usd"]), tol=1)
        check_str("Ozempic excluded from total (value_is_upper_limit)", "YES", (ozempic.get("value_is_upper_limit") or "").strip().upper())
    else:
        results.append(("Ozempic row", "docket 63136014", "NOT FOUND", "FAIL", ""))

    countable_status_counts = Counter(r["status"] for r in countable)
    for status, claimed_n in [
        ("ZERO_VALUE_LATER_FILER", 2), ("PAST_NOT_FORECAST", 3), ("ZERO_VALUE", 3),
        ("NO_SALES_DATA", 6), ("FORECAST", 3), ("ESTIMATE", 2),
    ]:
        check(f"Countable-rows status count: {status}", claimed_n, countable_status_counts.get(status), tol=0, note="within the 19 countable rows, not all 21")

    check("Total ftf_links.csv rows (final funnel stage)", 21, len(ftf_links), tol=0)

    jardiance = next((r for r in mkt_rows if r["rld_name"] == "Jardiance"), None)
    if jardiance:
        check("Jardiance CMS Part D spending (USD)", 15_087_135_357, to_f(jardiance["cms_spending_usd"]), tol=1)
    else:
        results.append(("Jardiance CMS spending", 15_087_135_357, "NOT FOUND", "FAIL", ""))

    check("Market value used (INR)", 4_558_496_509_503, mkt_val_inr, tol=1)
    check("Market value used (USD, approx)", 49.1e9, mkt_val_inr / fx, tol=0.1e9, note="rounded to $49.1B in report prose")

    with open(DATA_FINAL / "piv_list.csv", newline="", encoding="utf-8") as f:
        piv_by_id = {r["row_id"]: r for r in csv.DictReader(f)}

    epo_piv = piv_by_id.get("Epoprostenol Sodium|Injection|0. 5m/vial and 1.5 mg/vial|22260|Veletri")
    if epo_piv:
        check_str("Epoprostenol first_applicant_approval_date (PIV list)", "2021-01-15", epo_piv.get("first_applicant_approval_date"))
        check_str("Epoprostenol first_commercial_marketing_date (PIV list)", "2021-01-27", epo_piv.get("first_commercial_marketing_date"))
    sugam = next((r for r in val_rows if r["docket_id"] == "16988487"), None)
    if sugam:
        check_str("Sugammadex generic_launch_date (Sun's own NDC marketing start)", "2026-07-28", sugam.get("generic_launch_date"))

    jard_piv = piv_by_id.get("Empagliflozin|Tablets|10 mg and 25 mg|204629|Jardiance")
    if jard_piv:
        check_str("Jardiance first applicant (Zydus) approval date (PIV list)", "2022-08-03", jard_piv.get("first_applicant_approval_date"))

    with open(DATA_FINAL / "courtlistener_cases_sun_pharma.csv", newline="", encoding="utf-8") as f:
        cl_by_docket = {r["docket_id"]: r for r in csv.DictReader(f)}
    for docket, claimed_year in (("15005061", "2020"), ("15669054", "2019")):
        r = cl_by_docket.get(docket)
        actual_year = (r.get("date_terminated") or "")[:4] if r else None
        check_str(f"Palbociclib docket {docket} terminated year", claimed_year, actual_year)

    conf_counts = Counter(r["confidence"] for r in ftf_links)
    check("Confidence tier count: PROBABLE", 9, conf_counts.get("PROBABLE"), tol=0)
    check("Confidence tier count: POSSIBLE", 12, conf_counts.get("POSSIBLE"), tol=0)

    top5_andas = {"Risdiplam": 2, "Vismodegib": 1, "Lorlatinib": 1, "Niraparib Tosylate": 1, "Istradefylline": 1}
    by_drug_row = {r["drug_name"]: r for r in countable}
    for drug, claimed_n in top5_andas.items():
        r = by_drug_row.get(drug)
        check(f"Top-5 ANDA count (number_of_makers): {drug}", claimed_n, to_f(r["number_of_makers"]) if r else None, tol=0)

    check("Countable rows (21 minus 2 upper-limit-only)", 19, len(countable), tol=0)
    n_positive = sum(1 for r in countable if (to_f(r["value_base_usd"]) or 0) > 0)
    n_zero = len(countable) - n_positive
    check("Countable rows with positive base value", 5, n_positive, tol=0)
    check("Countable rows counted as zero", 14, n_zero, tol=0)
    check("Rows excluded as upper-limit-only (Ozempic + Rifaximin)", 2, len(val_rows) - len(countable), tol=0)

    probable_keys = {(r["piv_row_id"], r["docket_id"]) for r in ftf_links if r["confidence"] == "PROBABLE"}
    probable_rows = [r for r in countable if (r["piv_row_id"], r["docket_id"]) in probable_keys]
    pl = sum(to_f(r["value_low_usd"]) or 0 for r in probable_rows)
    pb = sum(to_f(r["value_base_usd"]) or 0 for r in probable_rows)
    ph = sum(to_f(r["value_high_usd"]) or 0 for r in probable_rows)
    check("PROBABLE-only total low (USD)", 13_927_840, pl, tol=1)
    check("PROBABLE-only total base (USD)", 38_307_225, pb, tol=1)
    check("PROBABLE-only total high (USD)", 76_597_566, ph, tol=1)
    check("PROBABLE-only total low (INR crore)", 129.4, pl * fx / 1e7, tol=0.1)
    check("PROBABLE-only total base (INR crore)", 355.9, pb * fx / 1e7, tol=0.1)
    check("PROBABLE-only total high (INR crore)", 711.7, ph * fx / 1e7, tol=0.1)
    check("PROBABLE-only total low (INR/share)", 0.54, (pl * fx) / shares, tol=0.01)
    check("PROBABLE-only total base (INR/share)", 1.48, (pb * fx) / shares, tol=0.01)
    check("PROBABLE-only total high (INR/share)", 2.97, (ph * fx) / shares, tol=0.01)
    check("PROBABLE-only total low (% of market value)", 0.028, (pl * fx) / mkt_val_inr * 100, tol=0.005)
    check("PROBABLE-only total base (% of market value)", 0.078, (pb * fx) / mkt_val_inr * 100, tol=0.005)
    check("PROBABLE-only total high (% of market value)", 0.156, (ph * fx) / mkt_val_inr * 100, tol=0.005)

    nourianz = next((r for r in mkt_rows if r["rld_name"] == "Nourianz"), None)
    if nourianz:
        check("Nourianz (Istradefylline) US-treated sales figure (USD)", 58_278_145.70, to_f(nourianz["brand_us_sales_usd"]), tol=1)
        check_str("Nourianz sales_year", "2024", nourianz.get("sales_year"))

    check("IRA medicare_share low/base/high", 30, assumptions["medicare_share"]["low"] * 100, tol=0)
    check("IRA medicare_share base", 50, assumptions["medicare_share"]["base"] * 100, tol=0)
    check("IRA medicare_share high", 70, assumptions["medicare_share"]["high"] * 100, tol=0)

    with open(DATA_FINAL / "valuation_assumptions.csv", newline="", encoding="utf-8") as f:
        price_ratio_note = next((r["note"] for r in csv.DictReader(f) if r["name"] == "price_ratio_1_makers"), "")
    results.append((
        "FDA price-ratio report sample period quoted as 2015-2017", "2015-2017",
        "2015-2017" if "2015-2017" in price_ratio_note else "NOT FOUND IN NOTE",
        "PASS" if "2015-2017" in price_ratio_note else "FAIL", "",
    ))

    with open(DATA_FINAL / "case_outcomes_sun_pharma.csv", newline="", encoding="utf-8") as f:
        co_rows = list(csv.DictReader(f))
    co_counts = Counter(r["classification"] for r in co_rows)
    terminated_reviewed = co_counts.get("SETTLED", 0) + co_counts.get("WON", 0) + co_counts.get("LOST", 0) + \
        co_counts.get("UNKNOWN", 0) + co_counts.get("UNKNOWN_LEAD_CASE", 0) + co_counts.get("UNKNOWN_MDL_TRANSFER", 0)
    terminated_total = terminated_reviewed + co_counts.get("NOT_FETCHED_YET", 0)
    check("Case-outcome sample: terminated dockets total", 125, terminated_total, tol=0)
    check("Case-outcome sample: terminated dockets reviewed", 62, terminated_reviewed, tol=0)
    check("Case-outcome sample: UNKNOWN (unreadable)", 29, co_counts.get("UNKNOWN"), tol=0)
    check("Case-outcome sample: UNKNOWN_LEAD_CASE", 3, co_counts.get("UNKNOWN_LEAD_CASE"), tol=0)
    check("Case-outcome sample: UNKNOWN_MDL_TRANSFER", 2, co_counts.get("UNKNOWN_MDL_TRANSFER"), tol=0)
    check("Case-outcome sample: classified (SETTLED+WON+LOST)", 28, co_counts.get("SETTLED", 0) + co_counts.get("WON", 0) + co_counts.get("LOST", 0), tol=0)
    check("Case-outcome sample: not yet reviewed", 63, co_counts.get("NOT_FETCHED_YET"), tol=0)

    try:
        agg_rows = load_xlsx_sheet(OUTPUTS / "event_study_results_sun_pharma.xlsx", "aggregate_stats")
        events_used = load_xlsx_sheet(OUTPUTS / "event_study_results_sun_pharma.xlsx", "events_used")
        claimed_stats = {
            ("nifty50", "CAR_0_1"): (0.14, 0.37, 0.71),
            ("niftypharma", "CAR_0_1"): (0.09, 0.29, 0.77),
        }
        for r in agg_rows:
            key = (r["benchmark"], r["window"])
            if key in claimed_stats:
                claimed_mean, claimed_t, claimed_p = claimed_stats[key]
                check(f"Event study mean CAR % ({key[0]}, {key[1]})", claimed_mean, (to_f(r["mean"]) or 0) * 100, tol=0.01)
                check(f"Event study t-stat ({key[0]}, {key[1]})", claimed_t, to_f(r["t_stat"]), tol=0.01)
                check(f"Event study p-value ({key[0]}, {key[1]})", claimed_p, to_f(r["p_value"]), tol=0.01)
        check("Event study: events used", 31, len(events_used), tol=0)

        sig_cols = [c for c in events_used[0].keys() if c.endswith("_individually_significant_5pct")]
        n_combos = len(events_used) * len(sig_cols)
        n_significant = sum(1 for r in events_used for c in sig_cols if r.get(c) is True)
        check("Event study: total event-window-benchmark combinations", 124, n_combos, tol=0)
        check("Event study: expected significant by chance at 5%", 6, round(0.05 * n_combos), tol=0)
        check("Event study: actually significant (matches chance)", 6, n_significant, tol=0)
    except FileNotFoundError:
        results.append(("Event study xlsx", "outputs/event_study_results_sun_pharma.xlsx", "NOT FOUND", "FAIL", ""))

    risdiplam = by_drug_row.get("Risdiplam")
    if risdiplam:
        pct_of_mv = to_f(risdiplam["value_base_usd"]) * fx / mkt_val_inr * 100
        results.append((
            "Largest row (Risdiplam) as % of market value, size argument", "~0.03%",
            f"{pct_of_mv:.4f}%", "PASS" if 0.02 <= pct_of_mv <= 0.04 else "FAIL", "",
        ))

    results.append((
        "Link funnel 54 / 52 / 25 / 24 (intermediate stages)", "54, 52, 25, 24",
        "NOT MECHANICALLY CHECKABLE", "UNVERIFIED (not a FAIL)",
        "These are historical row counts from superseded pipeline runs, narrated in docs/decision_log.md -- "
        "no current output file preserves the intermediate 54/52/25/24-row versions of ftf_links.csv to check "
        "them against mechanically. Only the final count (21, checked above) is verifiable against a live file.",
    ))

    return results


def write_report(results, logger):
    lines = [
        "# Report number-check", "",
        "Mechanically checks every number quoted in docs/report.md against the output files that produced it.",
        "Generated by src/23_phase7_number_check.py -- see that script for exactly what is and is not covered.",
        "",
        "| Claim | Report value | Actual value | Result | Note |",
        "|---|---|---|---|---|",
    ]
    n_fail = 0
    n_unverified = 0
    for label, claimed, actual, verdict, note in results:
        if verdict.startswith("FAIL"):
            n_fail += 1
        if verdict.startswith("UNVERIFIED"):
            n_unverified += 1
        lines.append(f"| {label} | {claimed} | {actual} | {verdict} | {note} |")
    lines.append("")
    lines.append(f"**{len(results)} claims checked: {len(results) - n_fail - n_unverified} PASS, {n_fail} FAIL, {n_unverified} UNVERIFIED.**")
    path = OUTPUTS / "report_number_check.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Wrote %s (%d PASS, %d FAIL, %d UNVERIFIED)", path, len(results) - n_fail - n_unverified, n_fail, n_unverified)
    return n_fail


def main() -> int:
    logger = setup_logging(STAGE)
    results = build_checks(logger)
    n_fail = write_report(results, logger)
    for label, claimed, actual, verdict, note in results:
        logger.info("%s: claimed=%s actual=%s -> %s", label, claimed, actual, verdict)
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
