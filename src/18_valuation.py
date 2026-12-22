"""
Phase 5: valuation model for the Sun Pharma pilot's 180-day exclusivity
opportunities, built directly from ftf_links.csv + market_inputs_sun_pharma.csv
(21 rows each, same (piv_row_id, docket_id) keys -- see docs/decision_log.md,
2026-11-29), data/final/valuation_assumptions.csv (every assumption this model
uses, each with low/base/high and a source where one exists), and
data/final/first_filer_evidence_sun_pharma.json (competitive_status, used for
the LATER_FILER rule below).

REWRITTEN 2026-11-29 for the "Rerun Phase 5 with these fixes" instruction.
See docs/decision_log.md for the full list of changes from the prior version.

Core formula (per row, for each of low/base/high):

    number_of_makers   = expected_sharers, +1 if authorized_generic == YES
    price_ratio         = FDA Dec-2019 "Generic Competition and Drug Prices"
                          AMP-based generic-to-brand ratio for that many
                          makers (10+ makers share one bucket -- the report
                          does not break out individual counts above 9)
    brand_sales         = brand_us_sales_usd (FORECAST rows) or
                          estimated_us_sales_usd (ESTIMATE rows), after the
                          IRA price-cut adjustment below if applicable
    exclusivity_revenue = brand_sales x (exclusivity_days / 365)
                          x volume_share_exclusivity x price_ratio
    profit              = exclusivity_revenue x contribution_margin
    value_today         = profit x probability_of_success
                          / (1 + discount_rate) ** years_to_launch

IRA Medicare price-negotiation adjustment (Task 5, 2026-11-29): for a row
with ira_selected == YES, if the row's expected launch year is at or after
ira_price_effective_year, brand_sales is reduced by
medicare_share x ira_discount before the formula above runs, where
ira_discount = 1 - (ira_negotiated_price_30day / ira_list_price_30day).
Caveats (see valuation_assumptions.csv's medicare_share note): this discount
is measured against IRA LIST price, not net price, so probably overstates
the true cut a little; and a drug leaves the negotiation programme once it
faces generic competition, which this model does not attempt to time
precisely.

Row status priority (checked in this order):
  1. ZERO_VALUE: zero_value_flag == "YES" in market_inputs (this now
     includes Sugammadex -- its 2026-07-28 launch date is preserved in the
     output as a note/"Phase 6 event", but is NOT valued; the prior
     IN_PROGRESS special-case was removed per instruction).
  2. ZERO_VALUE_LATER_FILER: competitive_status == "LIKELY_LATER_FILER" in
     first_filer_evidence_sun_pharma.json (checked by piv_row_id override
     first, then by nda_number) -- another company, not Sun, holds the
     approved/marketed generic and Sun's own standing is not consistent with
     sharing that exclusivity. Checked BEFORE the PAST_LIGHT rule below so
     that Afatinib and Midazolam (both PAST_LIGHT) get this explicit label
     rather than the generic PAST_NOT_FORECAST one. Jardiance was
     specifically re-checked (see first_filer_evidence's 204629 entry) and
     is UNDETERMINED, not LIKELY_LATER_FILER -- it does NOT get this label.
  3. PAST_NOT_FORECAST: row_type == "PAST_LIGHT" (remaining rows) -- a
     generic has already launched; only the generic launch date and any
     Sun-reported revenue are shown, not forecast.
  4. FULL rows with brand_us_sales_usd: FORECAST, computed directly.
  5. FULL rows with no brand_us_sales_usd but a populated
     estimated_us_sales_usd (us_sales_method == ESTIMATE_US_SHARE): ESTIMATE,
     computed the same way using estimated_us_sales_usd as the base figure.
     CMS spending (if present on the row) is shown as a cross-check only,
     never used in the computation itself.
  6. Otherwise: NO_SALES_DATA (a GAP row) -- left blank, never guessed.

Upper-limit/upside-only rows (market_inputs.value_is_upper_limit == "YES"): still
computed and shown per-row, but excluded from the company totals in
write_outputs() -- reported as an upper limit/upside case only, per instruction.
Originally used only for MINOR-strength rows; also used from 2026-11-29 for
rows whose competitive_status is UNDETERMINED with no evidence Sun is a
first/joint-first applicant (see docs/decision_log.md, Ozempic deep check).

years_to_launch: `expected_launch_date` from market_inputs if present, else
the PIV list's own `last_qualifying_patent_expiration` (FDA-sourced) as a
conservative fallback -- flagged in the row's notes when used, since it
likely understates value for SETTLED rows with an earlier, confidential
negotiated entry date.

Usage:
    python src/18_valuation.py [--check-only]

--check-only runs just the worked-example self-check (see
check_worked_example()) and exits, without touching ftf_links.csv/
market_inputs_sun_pharma.csv or writing any output files.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import sys
from pathlib import Path

from common import DATA_FINAL, OUTPUTS, setup_logging, validate_xlsx

STAGE = "18_valuation"
COMPANY = "Sun Pharma"
TODAY = datetime.date.today()

OUT_FIELDNAMES = [
    "piv_row_id", "docket_id", "drug_name", "rld_name", "nda_number",
    "status", "value_group", "confidence",
    "strength_role", "value_is_upper_limit",
    "number_of_makers", "price_ratio_bucket",
    "price_ratio_low", "price_ratio_base", "price_ratio_high",
    "brand_sales_usd_used", "sales_basis",
    "ira_adjustment_applied", "ira_discount_pct",
    "years_to_launch", "years_to_launch_basis",
    "value_low_usd", "value_base_usd", "value_high_usd",
    "generic_launch_date", "sun_reported_revenue_usd",
    "cms_cross_check", "reason", "notes",
]


def load_assumptions(logger) -> dict:
    path = DATA_FINAL / "valuation_assumptions.csv"
    if not path.exists():
        logger.error("%s not found", path)
        return None
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for r in rows:
        out[r["name"]] = {
            "low": float(r["low"]), "base": float(r["base"]), "high": float(r["high"]),
            "source_url": r["source_url"], "note": r["note"],
        }
    return out


def load_competitive_status(logger) -> dict:
    """Returns the parsed first_filer_evidence_sun_pharma.json, or {} if not
    found (the LATER_FILER rule simply never fires in that case)."""
    path = DATA_FINAL / "first_filer_evidence_sun_pharma.json"
    if not path.exists():
        logger.warning("%s not found -- ZERO_VALUE_LATER_FILER rule will not apply this run", path)
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def competitive_status_for(evidence: dict, piv_row_id: str, nda_number: str) -> tuple[str | None, str | None]:
    """Returns (competitive_status, competitive_reason) or (None, None),
    checking by_piv_row_id_override first (more specific), then by_nda_number."""
    override = (evidence.get("by_piv_row_id_override") or {}).get(piv_row_id)
    if override and "competitive_status" in override:
        return override["competitive_status"], override.get("competitive_reason")
    by_nda = (evidence.get("by_nda_number") or {}).get(nda_number.lstrip("0"))
    if not by_nda:
        by_nda = (evidence.get("by_nda_number") or {}).get(nda_number)
    if by_nda and "competitive_status" in by_nda:
        return by_nda["competitive_status"], by_nda.get("competitive_reason")
    return None, None


def price_ratio_bucket_name(n: int) -> str:
    return f"price_ratio_{min(n, 10)}_makers" if n < 10 else "price_ratio_10plus_makers"


def number_of_makers(market_row: dict) -> int | None:
    raw = (market_row.get("expected_sharers") or "").strip()
    if not raw:
        return None
    try:
        n = int(float(raw))
    except ValueError:
        return None
    if (market_row.get("authorized_generic") or "").strip().upper() == "YES":
        n += 1
    return n


def parse_date(s: str) -> datetime.date | None:
    s = (s or "").strip()
    if not s:
        return None
    # Some fields carry extra text after the date (e.g. a parenthetical) --
    # take only the leading YYYY-MM-DD token.
    token = s.split()[0] if s else ""
    try:
        return datetime.date.fromisoformat(token)
    except ValueError:
        return None


def years_to_launch(market_row: dict, piv_row: dict | None) -> tuple[float | None, str, int | None]:
    """Returns (years, basis_text, expected_launch_year_or_None)."""
    exp_launch = parse_date(market_row.get("expected_launch_date", ""))
    if exp_launch:
        years = max(0.0, (exp_launch - TODAY).days / 365.25)
        return years, f"expected_launch_date={exp_launch.isoformat()} (hand-researched, see market_inputs notes)", exp_launch.year
    if piv_row:
        expiry = parse_date(piv_row.get("last_qualifying_patent_expiration", ""))
        if expiry:
            years = max(0.0, (expiry - TODAY).days / 365.25)
            return years, (
                f"FALLBACK: no expected_launch_date researched -- used PIV list's own "
                f"last_qualifying_patent_expiration={expiry.isoformat()} (FDA-sourced) as a "
                f"conservative proxy. Likely UNDERSTATES value if this is a SETTLED row with an "
                f"earlier, confidential negotiated entry date."
            ), expiry.year
    return None, "no expected_launch_date and no PIV list patent-expiry date available", None


def compute_price_ratio_set(assumptions: dict, n_makers: int | None) -> dict | None:
    if n_makers is None or n_makers < 1:
        return None
    bucket = price_ratio_bucket_name(n_makers)
    if bucket not in assumptions:
        return None
    return {"bucket": bucket, **assumptions[bucket]}


def exclusivity_revenue(brand_sales: float, days: float, volume_share: float, price_ratio: float) -> float:
    return brand_sales * (days / 365.0) * volume_share * price_ratio


def pv_value(profit: float, probability: float, discount_rate: float, years: float) -> float:
    return profit * probability / ((1 + discount_rate) ** years)


def probability_for_status(assumptions: dict, litigation_status: str) -> dict:
    status = (litigation_status or "").strip().upper()
    if status == "SETTLED":
        return assumptions["probability_success_settled"]
    if status == "OPEN":
        return assumptions["probability_success_open"]
    # No litigation_status recorded -- treat conservatively as the OPEN base
    # rate rather than assuming success.
    return assumptions["probability_success_open"]


def ira_discount_fraction(market_row: dict) -> float | None:
    """1 - (negotiated / list), or None if the row lacks usable IRA prices."""
    try:
        negotiated = float(market_row.get("ira_negotiated_price_30day") or "")
        list_price = float(market_row.get("ira_list_price_30day") or "")
    except ValueError:
        return None
    if list_price <= 0:
        return None
    return max(0.0, 1.0 - negotiated / list_price)


def ira_adjusted_brand_sales(
    brand_sales: float, market_row: dict, assumptions: dict,
    expected_launch_year: int | None, scenario: str, logger,
) -> tuple[float, bool, float | None]:
    """Applies the Task-5 Medicare price-negotiation cut to brand_sales when
    applicable. Returns (possibly-adjusted sales, applied flag, discount
    fraction used-or-None). medicare_share varies by scenario the same way
    every other assumption does: HIGH medicare_share (biggest cut) feeds the
    pessimistic 'low' value scenario, LOW medicare_share (smallest cut) feeds
    the optimistic 'high' value scenario."""
    if (market_row.get("ira_selected") or "").strip().upper() != "YES":
        return brand_sales, False, None
    eff_year_raw = (market_row.get("ira_price_effective_year") or "").strip()
    if not eff_year_raw:
        return brand_sales, False, None
    try:
        eff_year = int(float(eff_year_raw))
    except ValueError:
        return brand_sales, False, None
    if expected_launch_year is None or expected_launch_year < eff_year:
        return brand_sales, False, None
    discount = ira_discount_fraction(market_row)
    if discount is None:
        logger.warning(
            "%s: ira_selected=YES and launch year %s >= effective year %s, but no usable "
            "ira_negotiated_price_30day/ira_list_price_30day -- no adjustment applied",
            market_row.get("piv_row_id", "?"), expected_launch_year, eff_year,
        )
        return brand_sales, False, None
    ms_key = "high" if scenario == "low" else ("low" if scenario == "high" else "base")
    medicare_share = assumptions["medicare_share"][ms_key]
    adjusted = brand_sales * (1 - medicare_share * discount)
    return adjusted, True, discount


def scenario_value(
    brand_sales: float, days: float, assumptions: dict, price_ratio_set: dict,
    probability_set: dict, years: float, scenario: str,
    market_row: dict | None = None, expected_launch_year: int | None = None,
    logger=None,
) -> tuple[float, bool, float | None]:
    """scenario is 'low', 'base', or 'high'. For 'low', every revenue/profit/
    probability input uses its LOW value and the discount rate uses its HIGH
    value (a higher discount rate is itself pessimistic) -- and the mirror
    image for 'high'. This is a simple pessimistic/optimistic bracket, not an
    independent-uncertainty Monte Carlo. Returns (value, ira_applied,
    ira_discount_used)."""
    if scenario == "base":
        vs, pr, margin, prob, disc = (
            assumptions["volume_share_exclusivity"]["base"], price_ratio_set["base"],
            assumptions["contribution_margin"]["base"], probability_set["base"],
            assumptions["discount_rate_sun_pharma"]["base"],
        )
    elif scenario == "low":
        vs, pr, margin, prob, disc = (
            assumptions["volume_share_exclusivity"]["low"], price_ratio_set["low"],
            assumptions["contribution_margin"]["low"], probability_set["low"],
            assumptions["discount_rate_sun_pharma"]["high"],
        )
    else:  # high
        vs, pr, margin, prob, disc = (
            assumptions["volume_share_exclusivity"]["high"], price_ratio_set["high"],
            assumptions["contribution_margin"]["high"], probability_set["high"],
            assumptions["discount_rate_sun_pharma"]["low"],
        )
    ira_applied, ira_disc = False, None
    if market_row is not None:
        brand_sales, ira_applied, ira_disc = ira_adjusted_brand_sales(
            brand_sales, market_row, assumptions, expected_launch_year, scenario, logger,
        )
    revenue = exclusivity_revenue(brand_sales, days, vs, pr)
    profit = revenue * margin
    return pv_value(profit, prob, disc, years), ira_applied, ira_disc


def check_worked_example(assumptions: dict, logger) -> bool:
    """REPLACED 2026-11-29 (Task 6) with the roadmap's exact two-scenario
    weighted-average test, superseding the prior single-scenario check.
    Shared inputs: $500M brand, 180/365 days, 50% margin, 50% probability,
    11% discount rate, 2 years. Scenario A (weight 0.6): 80% volume share,
    price ratio 0.61. Scenario B (weight 0.4): 40% volume share, price ratio
    0.46. Target: $18.33M, tolerance +/-$0.05M (an absolute tolerance, not a
    percentage one, per instruction)."""
    brand_sales = 500_000_000.0
    days = 180.0
    margin = 0.50
    probability = 0.50
    discount_rate = 0.11
    years = 2.0

    def scenario_pv(volume_share: float, price_ratio: float) -> float:
        revenue = exclusivity_revenue(brand_sales, days, volume_share, price_ratio)
        profit = revenue * margin
        return pv_value(profit, probability, discount_rate, years)

    value_a = scenario_pv(0.80, 0.61)
    value_b = scenario_pv(0.40, 0.46)
    weighted = 0.6 * value_a + 0.4 * value_b

    target = 18_330_000.0
    tolerance = 50_000.0
    diff = abs(weighted - target)
    passed = diff <= tolerance
    logger.info(
        "Worked-example check (Task 6, two-scenario weighted): Scenario A (w=0.6, vol=0.80, "
        "ratio=0.61) -> $%.2fM; Scenario B (w=0.4, vol=0.40, ratio=0.46) -> $%.2fM; "
        "weighted=$%.4fM (target $18.33M +/- $0.05M, diff=$%.0f) -- %s",
        value_a / 1e6, value_b / 1e6, weighted / 1e6, diff, "PASS" if passed else "FAIL",
    )
    return passed


def build_rows(assumptions: dict, evidence: dict, logger) -> list[dict]:
    with open(DATA_FINAL / "ftf_links.csv", newline="", encoding="utf-8") as f:
        links = [r for r in csv.DictReader(f) if r["company"] == COMPANY]
    with open(DATA_FINAL / "market_inputs_sun_pharma.csv", newline="", encoding="utf-8") as f:
        market = {(r["piv_row_id"], r["docket_id"]): r for r in csv.DictReader(f)}
    with open(DATA_FINAL / "piv_list.csv", newline="", encoding="utf-8") as f:
        piv_by_id = {r["row_id"]: r for r in csv.DictReader(f)}

    link_keys = [(r["piv_row_id"], r["docket_id"]) for r in links]
    market_keys = list(market.keys())
    if sorted(link_keys) != sorted(market_keys):
        logger.error(
            "ftf_links.csv and market_inputs_sun_pharma.csv row keys do not match "
            "(%d vs %d) -- aborting", len(link_keys), len(market_keys),
        )
        return None

    out_rows = []
    for link in links:
        key = (link["piv_row_id"], link["docket_id"])
        m = market[key]
        piv = piv_by_id.get(link["piv_row_id"])

        strength_role = (m.get("strength_role") or "UNKNOWN").strip()
        value_is_upper_limit = (m.get("value_is_upper_limit") or "NO").strip().upper()

        base_out = {
            "piv_row_id": link["piv_row_id"], "docket_id": link["docket_id"],
            "drug_name": m["drug_name"], "rld_name": m["rld_name"], "nda_number": m["nda_number"],
            "value_group": m["value_group"], "confidence": m["confidence"],
            "strength_role": strength_role, "value_is_upper_limit": value_is_upper_limit,
            "number_of_makers": "", "price_ratio_bucket": "",
            "price_ratio_low": "", "price_ratio_base": "", "price_ratio_high": "",
            "brand_sales_usd_used": "", "sales_basis": "",
            "ira_adjustment_applied": "NO", "ira_discount_pct": "",
            "years_to_launch": "", "years_to_launch_basis": "",
            "value_low_usd": "", "value_base_usd": "", "value_high_usd": "",
            "generic_launch_date": m.get("generic_launch_date", ""),
            "sun_reported_revenue_usd": m.get("sun_reported_revenue_usd", ""),
            "cms_cross_check": "", "reason": "", "notes": m.get("notes", ""),
        }

        is_sugammadex = m["nda_number"] == "22225"

        # --- 1. ZERO_VALUE (checked first -- overrides everything else, now
        #        including Sugammadex: its IN_PROGRESS special-case was
        #        removed per Task 2) ---
        if (m.get("zero_value_flag") or "").strip().upper() == "YES":
            reason = m.get("zero_value_reason", "")
            if is_sugammadex:
                reason = (
                    reason + " Sun's own launch date (2026-07-28) is preserved below as a Phase 6 "
                    "event for future tracking -- it is NOT valued in this Phase 5 model, since "
                    "exclusivity was extinguished rather than won."
                )
            base_out.update({
                "status": "ZERO_VALUE",
                "value_low_usd": 0, "value_base_usd": 0, "value_high_usd": 0,
                "reason": reason,
            })
            out_rows.append(base_out)
            continue

        # --- 2. ZERO_VALUE_LATER_FILER (Task 1) ---
        comp_status, comp_reason = competitive_status_for(evidence, link["piv_row_id"], m["nda_number"])
        if comp_status == "LIKELY_LATER_FILER":
            base_out.update({
                "status": "ZERO_VALUE_LATER_FILER",
                "value_low_usd": 0, "value_base_usd": 0, "value_high_usd": 0,
                "reason": f"competitive_status=LIKELY_LATER_FILER: {comp_reason}",
            })
            out_rows.append(base_out)
            continue

        # --- 3. PAST / PAST_LIGHT (not already handled above): not forecast ---
        if m["row_type"] == "PAST_LIGHT":
            base_out.update({"status": "PAST_NOT_FORECAST", "reason": "value_group=PAST -- a generic has already launched; not forecast per instruction"})
            out_rows.append(base_out)
            continue

        # --- 4/5/6. FULL rows: compute a forecast value ---
        n_makers = number_of_makers(m)
        pr_set = compute_price_ratio_set(assumptions, n_makers)
        yrs, yrs_basis, launch_year = years_to_launch(m, piv)
        probability_set = probability_for_status(assumptions, m.get("litigation_status", ""))

        if pr_set is None or yrs is None:
            base_out.update({
                "status": "INSUFFICIENT_DATA",
                "number_of_makers": n_makers if n_makers is not None else "",
                "years_to_launch_basis": yrs_basis,
                "reason": "missing number_of_makers/price_ratio or years_to_launch -- cannot compute",
            })
            out_rows.append(base_out)
            continue

        brand_us = (m.get("brand_us_sales_usd") or "").strip()
        estimated_us = (m.get("estimated_us_sales_usd") or "").strip()
        cms_spending = (m.get("cms_spending_usd") or "").strip()
        cms_note = ""
        if cms_spending:
            try:
                cms_val = float(cms_spending)
                base_for_ratio = float(brand_us) if brand_us else (float(estimated_us) if estimated_us else None)
                ratio_note = f" ({cms_val / base_for_ratio * 100:.0f}% of the US sales figure used below)" if base_for_ratio else ""
                cms_note = f"CMS cross-check only (not used in the computation): {m.get('cms_dataset', '')} = ${cms_val:,.0f}{ratio_note}."
            except ValueError:
                cms_note = f"CMS cross-check only: {cms_spending} ({m.get('cms_dataset', '')})."

        days = assumptions["exclusivity_days"]["base"]

        if brand_us or estimated_us:
            using_estimate = not brand_us
            brand_sales = float(estimated_us) if using_estimate else float(brand_us)
            vlow, ira_lo, disc_lo = scenario_value(brand_sales, days, assumptions, pr_set, probability_set, yrs, "low", m, launch_year, logger)
            vbase, ira_base, disc_base = scenario_value(brand_sales, days, assumptions, pr_set, probability_set, yrs, "base", m, launch_year, logger)
            vhigh, ira_hi, disc_hi = scenario_value(brand_sales, days, assumptions, pr_set, probability_set, yrs, "high", m, launch_year, logger)
            ira_applied_any = ira_lo or ira_base or ira_hi
            status = "ESTIMATE" if using_estimate else "FORECAST"
            sales_basis = (
                f"US (ESTIMATE_US_SHARE: {m.get('us_sales_method_source', '')})" if using_estimate
                else "US (company-reported)"
            )
            reason = ""
            if using_estimate:
                reason = f"No company-reported US figure; used estimated_us_sales_usd (US company-wide revenue share applied to global sales, see us_sales_method_source)."
            if value_is_upper_limit == "YES":
                basis = (
                    "strength_role=MINOR -- see market_inputs' strength_role_source"
                    if strength_role == "MINOR"
                    else "see this row's notes for why"
                )
                reason = (reason + " " if reason else "") + (
                    f"value_is_upper_limit=YES: value reported as an upper limit/upside case only, "
                    f"EXCLUDED from the company total -- {basis}."
                )
            base_out.update({
                "status": status,
                "number_of_makers": n_makers, "price_ratio_bucket": pr_set["bucket"],
                "price_ratio_low": pr_set["low"], "price_ratio_base": pr_set["base"], "price_ratio_high": pr_set["high"],
                "brand_sales_usd_used": round(brand_sales, 2), "sales_basis": sales_basis,
                "ira_adjustment_applied": "YES" if ira_applied_any else "NO",
                "ira_discount_pct": round((disc_base or 0) * 100, 2) if ira_applied_any else "",
                "years_to_launch": round(yrs, 4), "years_to_launch_basis": yrs_basis,
                "value_low_usd": round(vlow, 2), "value_base_usd": round(vbase, 2), "value_high_usd": round(vhigh, 2),
                "cms_cross_check": cms_note,
                "reason": reason,
            })
            out_rows.append(base_out)
            continue

        # --- GAP: no US figure and no estimate available -- left blank ---
        base_out.update({
            "status": "NO_SALES_DATA",
            "number_of_makers": n_makers, "price_ratio_bucket": pr_set["bucket"] if pr_set else "",
            "years_to_launch": round(yrs, 4), "years_to_launch_basis": yrs_basis,
            "cms_cross_check": cms_note,
            "reason": "GAP: no company-reported US figure and no estimated_us_sales_usd available -- left blank, not guessed.",
        })
        out_rows.append(base_out)

    return out_rows


def write_outputs(rows: list[dict], assumptions: dict, logger) -> None:
    out_path = DATA_FINAL / "valuation_results_sun_pharma.csv"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=OUT_FIELDNAMES)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in OUT_FIELDNAMES})
    tmp_path.replace(out_path)
    logger.info("Wrote %d rows to %s", len(rows), out_path)

    def _is_number(x):
        try:
            float(x)
            return True
        except (TypeError, ValueError):
            return False

    # MINOR-strength rows are excluded from company totals (reported as an
    # upper limit only, per Task 4) -- everything else that has a numeric
    # value counts.
    countable = [r for r in rows if (r.get("value_is_upper_limit") or "NO").strip().upper() != "YES"]
    excluded = [r for r in rows if r not in countable]

    total_low = sum(float(r["value_low_usd"]) for r in countable if _is_number(r.get("value_low_usd")))
    total_base = sum(float(r["value_base_usd"]) for r in countable if _is_number(r.get("value_base_usd")))
    total_high = sum(float(r["value_high_usd"]) for r in countable if _is_number(r.get("value_high_usd")))

    fx = assumptions["usd_inr_rate"]["base"]
    shares = assumptions["sun_pharma_shares_outstanding"]["base"]
    market_value_inr = assumptions["sun_pharma_market_value_inr"]["base"]

    total_low_inr_crore = total_low * fx / 1e7
    total_base_inr = total_base * fx
    total_base_inr_crore = total_base_inr / 1e7
    total_high_inr_crore = total_high * fx / 1e7
    total_low_per_share_inr = (total_low * fx) / shares
    total_base_per_share_inr = total_base_inr / shares
    total_high_per_share_inr = (total_high * fx) / shares
    total_low_pct_market_value = (total_low * fx) / market_value_inr * 100
    total_base_pct_market_value = total_base_inr / market_value_inr * 100
    total_high_pct_market_value = (total_high * fx) / market_value_inr * 100

    totals = {
        "total_value_low_usd": round(total_low, 2),
        "total_value_base_usd": round(total_base, 2),
        "total_value_high_usd": round(total_high, 2),
        "total_value_low_inr_crore": round(total_low_inr_crore, 2),
        "total_value_base_inr_crore": round(total_base_inr_crore, 2),
        "total_value_high_inr_crore": round(total_high_inr_crore, 2),
        "total_value_low_per_share_inr": round(total_low_per_share_inr, 4),
        "total_value_base_per_share_inr": round(total_base_per_share_inr, 4),
        "total_value_high_per_share_inr": round(total_high_per_share_inr, 4),
        "total_value_low_pct_of_market_value": round(total_low_pct_market_value, 4),
        "total_value_base_pct_of_market_value": round(total_base_pct_market_value, 4),
        "total_value_high_pct_of_market_value": round(total_high_pct_market_value, 4),
        "usd_inr_rate_used": fx,
        "shares_outstanding_used": shares,
        "market_value_inr_used": market_value_inr,
        "rows_excluded_upper_limit_only": len(excluded),
        "rows_excluded_piv_row_ids": "; ".join(r["piv_row_id"] for r in excluded),
    }

    # --- Sensitivity: one-at-a-time perturbation of each assumption ---
    sensitivity_rows = []
    base_assumption_names = [n for n in assumptions if n not in ("sun_pharma_market_value_inr",)]
    for name in base_assumption_names:
        low_val, high_val = assumptions[name]["low"], assumptions[name]["high"]
        if low_val == high_val:
            sensitivity_rows.append({"assumption": name, "total_at_low": total_base, "total_at_high": total_base, "swing_usd": 0.0})
            continue
        perturbed_assumptions_low = {k: dict(v) for k, v in assumptions.items()}
        perturbed_assumptions_low[name] = dict(assumptions[name])
        perturbed_assumptions_low[name]["base"] = low_val
        rows_low = build_rows_with_assumptions(perturbed_assumptions_low, logger)
        countable_low = [r for r in rows_low if (r.get("value_is_upper_limit") or "NO").strip().upper() != "YES"]
        total_low_p = sum(float(r["value_base_usd"]) for r in countable_low if _is_number(r.get("value_base_usd")))

        perturbed_assumptions_high = {k: dict(v) for k, v in assumptions.items()}
        perturbed_assumptions_high[name] = dict(assumptions[name])
        perturbed_assumptions_high[name]["base"] = high_val
        rows_high = build_rows_with_assumptions(perturbed_assumptions_high, logger)
        countable_high = [r for r in rows_high if (r.get("value_is_upper_limit") or "NO").strip().upper() != "YES"]
        total_high_p = sum(float(r["value_base_usd"]) for r in countable_high if _is_number(r.get("value_base_usd")))

        sensitivity_rows.append({
            "assumption": name, "total_at_low": round(total_low_p, 2),
            "total_at_high": round(total_high_p, 2), "swing_usd": round(abs(total_high_p - total_low_p), 2),
        })
    sensitivity_rows.sort(key=lambda r: -r["swing_usd"])

    sens_path = DATA_FINAL / "valuation_sensitivity_sun_pharma.csv"
    tmp_sens = sens_path.with_suffix(sens_path.suffix + ".tmp")
    with open(tmp_sens, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["assumption", "total_at_low", "total_at_high", "swing_usd"])
        writer.writeheader()
        writer.writerows(sensitivity_rows)
    tmp_sens.replace(sens_path)
    logger.info("Wrote sensitivity table to %s", sens_path)

    write_xlsx(rows, totals, sensitivity_rows, logger)

    logger.info("Company totals: %s", totals)
    logger.info("Top 3 sensitivities: %s", sensitivity_rows[:3])


def build_rows_with_assumptions(assumptions: dict, logger) -> list[dict]:
    evidence = load_competitive_status(logger)
    return build_rows(assumptions, evidence, logger)


def write_xlsx(rows, totals, sensitivity_rows, logger) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "valuation_results"
    ws.append(OUT_FIELDNAMES)
    for r in rows:
        ws.append([r.get(k, "") for k in OUT_FIELDNAMES])

    ws2 = wb.create_sheet("company_totals")
    ws2.append(["metric", "value"])
    for k, v in totals.items():
        ws2.append([k, v])

    ws3 = wb.create_sheet("sensitivity")
    ws3.append(["assumption", "total_at_low_usd", "total_at_high_usd", "swing_usd"])
    for r in sensitivity_rows:
        ws3.append([r["assumption"], r["total_at_low"], r["total_at_high"], r["swing_usd"]])

    xlsx_path = OUTPUTS / "valuation_results_sun_pharma.xlsx"
    xlsx_tmp = xlsx_path.with_name(xlsx_path.stem + ".tmp.xlsx")
    wb.save(xlsx_tmp)
    if not validate_xlsx(xlsx_tmp, logger):
        logger.error("xlsx validation failed -- not replacing existing file")
        xlsx_tmp.unlink()
        return
    xlsx_tmp.replace(xlsx_path)
    logger.info("Wrote %s", xlsx_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Run only the worked-example self-check")
    args = parser.parse_args()

    logger = setup_logging(STAGE)
    assumptions = load_assumptions(logger)
    if assumptions is None:
        return 1

    passed = check_worked_example(assumptions, logger)
    if args.check_only:
        return 0 if passed else 1
    if not passed:
        logger.error("Worked-example self-check FAILED -- aborting before computing real rows")
        return 1

    evidence = load_competitive_status(logger)
    rows = build_rows(assumptions, evidence, logger)
    if rows is None:
        return 1

    write_outputs(rows, assumptions, logger)
    return 0


if __name__ == "__main__":
    sys.exit(main())
