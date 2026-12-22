"""
Phase 6: event study, Sun Pharma only.

NUMBERING NOTE: the roadmap calls for `src/19_event_study.py`, but this
project already has `19_match_cms_spending.py` and `20_refine_market_inputs.py`
(both committed as part of Phase 5's prerequisites) -- so this script is
`21_event_study.py`, the next free number, to avoid overwriting committed
work. Flagged in docs/decision_log.md.

METHODOLOGY DEVIATION FROM THE ROADMAP (approved by the user, 2026-11-29):
the roadmap asks for events "from Sun Pharma's own BSE/NSE corporate
announcements." Checked directly: Sun Pharma's own Regulation 30 BSE/NSE
disclosure feed (https://sunpharma.com/disclosure-under-regulation-30/,
2022-2026) contains ZERO drug-specific announcements for any of the 21
Phase 5 rows -- these are all generic small-molecule ANDA events, below
SEBI's materiality disclosure threshold relative to Sun's ~INR 4.5 lakh
crore market cap (confirmed by contrast: Dr. Reddy's issued a press release
for the first-to-market Sugammadex launch on the same day Sun also launched;
Sun did not). With the user's explicit approval, this script uses the best
publicly available first-disclosure date instead for each event -- a
CourtListener/PACER docket filed/terminated date (this project's own,
already-fetched primary court record) or an FDA Drugs@FDA/NDC Directory
approval/marketing-start date for Sun's own launches -- every one explicitly
labeled EVENT_SOURCE_TYPE so it is never mistaken for a Sun stock-exchange
disclosure.

Event list, estimation method, outputs: see docs/decision_log.md for the
full writeup. Summary:
  - Events = one per (docket, event_type) for all 18 distinct dockets behind
    the 21 ftf_links.csv rows, using CourtListener's own date_filed/
    date_terminated fields, plus 3 Sun-own-launch events and 1 extra
    court-decision event (Risdiplam claim-construction ruling).
  - All raw dates are US-timezone-sourced (PACER filings during US court
    hours; FDA/NDC dates); IST is always well past 15:30 by the time of
    origin (US business hours = ~7:30pm-5:30am IST), so EVERY event's
    trading day is the next NSE trading day strictly after the raw date --
    applied uniformly, not case-by-case guessed.
  - Events within 2 trading days of a Sun quarterly-results date or a major
    Sun corporate announcement (M&A) are dropped, logged with why.
  - Market model: Sun's daily log return regressed on Nifty 50's (then,
    robustness check, Nifty Pharma's) daily log return over trading days
    -250..-30 before the event day. Abnormal return = actual - expected.
  - CAR[0,+1] and CAR[-1,+3], one-sample t-test across events for each
    window x benchmark.
  - Dollar-impact = CAR x (Sun's closing price on the event day x today's
    shares outstanding) -- i.e. event-day market cap, not today's -- vs.
    the summed Phase 5 base value of the drug(s) tied to that docket.

Usage:
    python src/21_event_study.py
"""
from __future__ import annotations

import csv
import datetime
import sys

import numpy as np
import pandas as pd
import yfinance as yf
from scipy import stats

from common import DATA_FINAL, DATA_RAW, OUTPUTS, setup_logging, validate_xlsx

STAGE = "21_event_study"
TODAY = datetime.date.today()
DATA_RAW_PRICES = DATA_RAW / "prices"
CHARTS_DIR = OUTPUTS / "charts"

TICKERS = {"sun": "SUNPHARMA.NS", "nifty50": "^NSEI", "niftypharma": "^CNXPHARMA"}

EST_WINDOW_START = -250
EST_WINDOW_END = -30
CAR_WINDOWS = {"CAR_0_1": (0, 1), "CAR_m1_3": (-1, 3)}

# --- Sun Pharma quarterly-results / board-meeting dates ------------------
# Sources: 2017-2022 from trendlyne.com's board-meeting history for
# SUNPHARMA; 2023-2026 read directly off sunpharma.com's own Regulation 30
# disclosure feed (board-meeting-outcome / earnings-call-disclosure entries).
# This list is used ONLY for the "drop events within 2 trading days of
# quarterly results" rule -- a missed minor date would only make the rule
# slightly less conservative, not wrong in the other direction.
QUARTERLY_RESULTS_DATES = [
    "2017-02-14", "2017-05-26", "2017-11-14",
    "2018-02-14", "2018-08-14", "2018-11-14",
    "2019-02-12", "2019-08-13", "2019-11-07",
    "2020-02-06", "2020-07-31", "2020-11-03",
    "2021-01-29", "2021-07-30", "2021-11-02",
    "2022-01-31", "2022-07-29", "2022-11-01",
    "2023-01-31", "2023-05-26", "2023-08-03", "2023-11-01",
    "2024-01-31", "2024-05-22", "2024-08-01", "2024-10-28",
    "2025-01-31", "2025-05-22", "2025-07-31", "2025-11-05",
    "2026-01-31", "2026-05-20", "2026-07-31", "2026-10-30",
]

# --- Other major Sun Pharma corporate announcements (M&A) -----------------
# Used for the same "drop if within 2 trading days" rule, second half of the
# instruction ("...or another major Sun announcement"). Not exhaustive --
# the large, unambiguous M&A events only, each independently well-known.
MAJOR_ANNOUNCEMENT_DATES = {
    "2023-01-19": "Agreement to acquire Concert Pharmaceuticals Inc. announced",
    "2023-03-06": "Completion of acquisition of Concert Pharmaceuticals",
    "2024-01-18": "Definitive merger agreement to acquire all outstanding Taro shares",
    "2024-06-24": "Completion of acquisition of all outstanding shares of Taro",
    "2025-03-10": "Agreement to acquire Checkpoint Therapeutics announced",
    "2025-05-30": "Completion of acquisition of Checkpoint Therapeutics",
    "2026-04-27": "Intimation of acquisition of Organon & Co.",
}

# --- Events ----------------------------------------------------------------
# docket_id ties back to data/final/courtlistener_cases_sun_pharma.csv
# (date_filed/date_terminated, this project's own already-fetched PACER
# data) and to data/final/ftf_links.csv / valuation_results_sun_pharma.csv
# (drugs_value_base_usd_sum computed at runtime from valuation output, not
# hardcoded here, so it can never drift out of sync with Phase 5).
EVENTS = [
    {"event_id": "6179004_filed", "docket_id": "6179004", "drug_names": ["Afatinib Dimaleate"], "event_type": "LITIGATION_FILED", "raw_date": "2017-10-20", "source": "CourtListener docket 6179004 date_filed (Boehringer Ingelheim Pharmaceuticals, Inc. v. Sun Pharmaceutical Industries)", "source_type": "COURT_RECORD"},
    {"event_id": "6179004_terminated", "docket_id": "6179004", "drug_names": ["Afatinib Dimaleate"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2018-05-02", "source": "CourtListener docket 6179004 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "14580064_filed", "docket_id": "14580064", "drug_names": ["Empagliflozin and Linagliptin", "Empagliflozin"], "event_type": "LITIGATION_FILED", "raw_date": "2018-11-08", "source": "CourtListener docket 14580064 date_filed (Boehringer Ingelheim Pharmaceuticals Inc. v. Sun Pharmaceutical Industries -- Glyxambi/Jardiance)", "source_type": "COURT_RECORD"},
    {"event_id": "14580064_terminated", "docket_id": "14580064", "drug_names": ["Empagliflozin and Linagliptin", "Empagliflozin"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2025-07-30", "source": "CourtListener docket 14580064 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "17532069_filed", "docket_id": "17532069", "drug_names": ["Empagliflozin, Linagliptan and Metformin Hydrochloride"], "event_type": "LITIGATION_FILED", "raw_date": "2020-08-28", "source": "CourtListener docket 17532069 date_filed (Trijardy XR)", "source_type": "COURT_RECORD"},
    {"event_id": "6421515_filed", "docket_id": "6421515", "drug_names": ["Epoprostenol Sodium"], "event_type": "LITIGATION_FILED", "raw_date": "2017-07-07", "source": "CourtListener docket 6421515 date_filed (Actelion Pharmaceuticals Ltd. v. Sun Pharmaceutical Industries)", "source_type": "COURT_RECORD"},
    {"event_id": "6421515_terminated", "docket_id": "6421515", "drug_names": ["Epoprostenol Sodium"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2019-08-21", "source": "CourtListener docket 6421515 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "6421515_launch", "docket_id": "6421515", "drug_names": ["Epoprostenol Sodium"], "event_type": "SUN_FDA_LAUNCH", "raw_date": "2021-01-27", "source": "FDA Paragraph IV list first_commercial_marketing_date for NDA 22260 (Sun Pharm ANDA 210473)", "source_type": "FDA_RECORD"},
    {"event_id": "71907771_filed", "docket_id": "71907771", "drug_names": ["Istradefylline"], "event_type": "LITIGATION_FILED", "raw_date": "2025-11-13", "source": "CourtListener docket 71907771 date_filed (Kyowa Kirin Co., Ltd. v. Sun Pharmaceutical Industries Ltd.)", "source_type": "COURT_RECORD"},
    {"event_id": "17383331_filed", "docket_id": "17383331", "drug_names": ["Ivacaftor"], "event_type": "LITIGATION_FILED", "raw_date": "2020-07-24", "source": "CourtListener docket 17383331 date_filed (Vertex Pharmaceuticals Incorporated v. Sun Pharmaceutical Industries)", "source_type": "COURT_RECORD"},
    {"event_id": "17383331_terminated", "docket_id": "17383331", "drug_names": ["Ivacaftor"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2024-01-02", "source": "CourtListener docket 17383331 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "74907916_filed", "docket_id": "74907916", "drug_names": ["Lorlatinib"], "event_type": "LITIGATION_FILED", "raw_date": "2026-10-01", "source": "CourtListener docket 74907916 date_filed (Pfizer Inc. v. Sun Pharmaceutical Industries Limited)", "source_type": "COURT_RECORD"},
    {"event_id": "61610176_filed", "docket_id": "61610176", "drug_names": ["Midazolam"], "event_type": "LITIGATION_FILED", "raw_date": "2021-12-10", "source": "CourtListener docket 61610176 date_filed (InfoRLife SA v. Sun Pharmaceutical Industries Limited)", "source_type": "COURT_RECORD"},
    {"event_id": "61610176_terminated", "docket_id": "61610176", "drug_names": ["Midazolam"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2023-02-28", "source": "CourtListener docket 61610176 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "71388646_filed", "docket_id": "71388646", "drug_names": ["Niraparib Tosylate"], "event_type": "LITIGATION_FILED", "raw_date": "2025-09-18", "source": "CourtListener docket 71388646 date_filed (GlaxoSmithKline LLC v. Sun Pharmaceutical Industries Ltd.)", "source_type": "COURT_RECORD"},
    {"event_id": "15005061_filed", "docket_id": "15005061", "drug_names": ["Palbociclib"], "event_type": "LITIGATION_FILED", "raw_date": "2019-04-25", "source": "CourtListener docket 15005061 date_filed (Pfizer Inc. v. Sun Pharmaceutical Industries, Ltd.)", "source_type": "COURT_RECORD"},
    {"event_id": "15005061_terminated", "docket_id": "15005061", "drug_names": ["Palbociclib"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2020-10-20", "source": "CourtListener docket 15005061 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "15669054_filed", "docket_id": "15669054", "drug_names": ["Palbociclib"], "event_type": "LITIGATION_FILED", "raw_date": "2019-04-29", "source": "CourtListener docket 15669054 date_filed (Pfizer Inc. v. Sun Pharma Global FZE)", "source_type": "COURT_RECORD"},
    {"event_id": "15669054_terminated", "docket_id": "15669054", "drug_names": ["Palbociclib"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2019-07-18", "source": "CourtListener docket 15669054 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "14995782_filed", "docket_id": "14995782", "drug_names": ["Rifaximin"], "event_type": "LITIGATION_FILED", "raw_date": "2019-04-24", "source": "CourtListener docket 14995782 date_filed (Salix Pharmaceuticals Ltd. v. Sun Pharmaceuticals Industries)", "source_type": "COURT_RECORD"},
    {"event_id": "14995782_terminated", "docket_id": "14995782", "drug_names": ["Rifaximin"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2020-09-25", "source": "CourtListener docket 14995782 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "69386219_filed", "docket_id": "69386219", "drug_names": ["Risdiplam"], "event_type": "LITIGATION_FILED", "raw_date": "2024-11-18", "source": "CourtListener docket 69386219 date_filed (Genentech, Inc. v. Sun Pharmaceutical Industries, Ltd)", "source_type": "COURT_RECORD"},
    {"event_id": "69386219_claimconstruction", "docket_id": "69386219", "drug_names": ["Risdiplam"], "event_type": "COURT_DECISION", "raw_date": "2026-10-23", "source": "Docket 69386219 claim-construction opinion (crystalline Form A, US Patent No. 9,586,955) -- per docs/decision_log.md's Risdiplam research entry", "source_type": "COURT_RECORD"},
    {"event_id": "68948308_filed", "docket_id": "68948308", "drug_names": ["Selenious Acid"], "event_type": "LITIGATION_FILED", "raw_date": "2024-07-16", "source": "CourtListener docket 68948308 date_filed (American Regent, Inc. v. Sun Pharmaceutical Industries Limited)", "source_type": "COURT_RECORD"},
    {"event_id": "68948308_terminated", "docket_id": "68948308", "drug_names": ["Selenious Acid"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2024-11-21", "source": "CourtListener docket 68948308 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "68948308_launch", "docket_id": "68948308", "drug_names": ["Selenious Acid"], "event_type": "SUN_FDA_LAUNCH", "raw_date": "2025-02-20", "source": "Drugs@FDA Submissions.txt, Sun Pharm ANDA 219547 final approval for the 600 mcg/10 mL strength (per docs/decision_log.md's Selenious Acid research entry) -- approval date, not a separately-confirmed NDC marketing-start date", "source_type": "FDA_RECORD"},
    {"event_id": "63136014_filed", "docket_id": "63136014", "drug_names": ["Semaglutide"], "event_type": "LITIGATION_FILED", "raw_date": "2022-03-04", "source": "CourtListener docket 63136014 date_filed (Novo Nordisk A/S v. Sun Pharmaceutical Industries Ltd.)", "source_type": "COURT_RECORD"},
    {"event_id": "63136014_terminated", "docket_id": "63136014", "drug_names": ["Semaglutide"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2024-10-16", "source": "CourtListener docket 63136014 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "16988487_filed", "docket_id": "16988487", "drug_names": ["Sugammadex Sodium"], "event_type": "LITIGATION_FILED", "raw_date": "2020-03-18", "source": "CourtListener docket 16988487 date_filed (Merck Sharp & Dohme B.V. v. Sun Pharmaceutical Industries)", "source_type": "COURT_RECORD"},
    {"event_id": "16988487_terminated", "docket_id": "16988487", "drug_names": ["Sugammadex Sodium"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2020-08-24", "source": "CourtListener docket 16988487 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "16988487_launch", "docket_id": "16988487", "drug_names": ["Sugammadex Sodium"], "event_type": "SUN_FDA_LAUNCH", "raw_date": "2026-07-28", "source": "Drugs@FDA Submissions.txt + NDC Directory product.txt, Sun Pharm ANDA 214319, STARTMARKETINGDATE 20260728", "source_type": "FDA_RECORD"},
    {"event_id": "68180587_filed", "docket_id": "68180587", "drug_names": ["Trifarotene"], "event_type": "LITIGATION_FILED", "raw_date": "2024-01-19", "source": "CourtListener docket 68180587 date_filed (Galderma Laboratories, L.P. v. Taro Pharmaceuticals Inc. -- Taro is a Sun Pharma subsidiary)", "source_type": "COURT_RECORD"},
    {"event_id": "68180587_terminated", "docket_id": "68180587", "drug_names": ["Trifarotene"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2024-07-08", "source": "CourtListener docket 68180587 date_terminated", "source_type": "COURT_RECORD"},
    {"event_id": "70540931_filed", "docket_id": "70540931", "drug_names": ["Vismodegib"], "event_type": "LITIGATION_FILED", "raw_date": "2025-06-13", "source": "CourtListener docket 70540931 date_filed (Genentech, Inc. v. Sun Pharmaceutical Industries Ltd)", "source_type": "COURT_RECORD"},
    {"event_id": "70540931_terminated", "docket_id": "70540931", "drug_names": ["Vismodegib"], "event_type": "LITIGATION_TERMINATED", "raw_date": "2026-02-25", "source": "CourtListener docket 70540931 date_terminated", "source_type": "COURT_RECORD"},
]


def fetch_prices(logger) -> dict[str, pd.DataFrame]:
    DATA_RAW_PRICES.mkdir(parents=True, exist_ok=True)
    out = {}
    download_date = TODAY.isoformat()
    for key, ticker in TICKERS.items():
        df = yf.download(ticker, start="2015-01-01", progress=False, auto_adjust=False)
        if df.empty:
            logger.error("yfinance returned no data for %s", ticker)
            raise SystemExit(1)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df[["Close"]].rename(columns={"Close": "close"})
        df.index.name = "date"
        path = DATA_RAW_PRICES / f"{key}_{ticker.replace('^', '').replace('.', '_')}_downloaded_{download_date}.csv"
        df.to_csv(path)
        logger.info("Fetched %s: %d rows (%s to %s), saved %s", ticker, len(df), df.index.min().date(), df.index.max().date(), path)
        out[key] = df
    return out


def build_trading_calendar(sun_px: pd.DataFrame) -> pd.DatetimeIndex:
    return sun_px.index


def next_trading_day_strictly_after(calendar: pd.DatetimeIndex, raw_date: pd.Timestamp) -> pd.Timestamp | None:
    later = calendar[calendar > raw_date]
    return later.min() if len(later) else None


def trading_day_distance(calendar: pd.DatetimeIndex, day_a: pd.Timestamp, day_b: pd.Timestamp) -> int:
    pos_a = calendar.get_indexer([day_a])[0]
    pos_b = calendar.get_indexer([day_b])[0]
    return abs(pos_a - pos_b)


def check_proximity_to_major_dates(calendar, event_day, logger) -> str | None:
    for raw in QUARTERLY_RESULTS_DATES:
        ts = pd.Timestamp(raw)
        later = calendar[calendar >= ts]
        anchor = later.min() if len(later) else None
        if anchor is None:
            continue
        if trading_day_distance(calendar, event_day, anchor) <= 2:
            return f"within 2 trading days of Sun quarterly results ({raw})"
    for raw, desc in MAJOR_ANNOUNCEMENT_DATES.items():
        ts = pd.Timestamp(raw)
        later = calendar[calendar >= ts]
        anchor = later.min() if len(later) else None
        if anchor is None:
            continue
        if trading_day_distance(calendar, event_day, anchor) <= 2:
            return f"within 2 trading days of a major Sun announcement ({raw}: {desc})"
    return None


def log_return(px: pd.Series) -> pd.Series:
    return np.log(px / px.shift(1))


def market_model_car(sun_ret, bench_ret, calendar, event_pos, window) -> tuple[float, float, float, int, float, float]:
    """Returns (car, alpha, beta, n_estimation_days, residual_std, scar).

    scar ("standardized CAR") = car / (residual_std * sqrt(window_length)) --
    the standard single-event event-study test statistic (MacKinlay 1997):
    it asks whether THIS event's own CAR is large relative to the normal
    day-to-day noise in Sun's return left unexplained by the market model
    during the estimation window, independent of the across-events t-test
    reported separately in aggregate_stats. Used to judge whether any
    individual event's dollar-impact comparison (section 4) is a real signal
    or just estimation noise."""
    est_start = event_pos + EST_WINDOW_START
    est_end = event_pos + EST_WINDOW_END
    if est_start < 0:
        raise ValueError("estimation window runs before available price history")
    est_slice = slice(est_start, est_end + 1)
    y = sun_ret.iloc[est_slice].values
    x = bench_ret.iloc[est_slice].values
    mask = ~(np.isnan(y) | np.isnan(x))
    y, x = y[mask], x[mask]
    beta, alpha = np.polyfit(x, y, 1)
    residuals = y - (alpha + beta * x)
    residual_std = float(np.std(residuals, ddof=2))
    w_lo, w_hi = window
    lo_pos, hi_pos = event_pos + w_lo, event_pos + w_hi
    ar_sum = 0.0
    n_window_days = 0
    for pos in range(lo_pos, hi_pos + 1):
        actual = sun_ret.iloc[pos]
        expected = alpha + beta * bench_ret.iloc[pos]
        if not (np.isnan(actual) or np.isnan(bench_ret.iloc[pos])):
            ar_sum += actual - expected
            n_window_days += 1
    scar = ar_sum / (residual_std * np.sqrt(n_window_days)) if residual_std > 0 and n_window_days > 0 else float("nan")
    return ar_sum, alpha, beta, mask.sum(), residual_std, scar


def main() -> int:
    logger = setup_logging(STAGE)

    prices = fetch_prices(logger)
    sun_px = prices["sun"]["close"]
    n50_px = prices["nifty50"]["close"]
    nph_px = prices["niftypharma"]["close"]

    calendar = sun_px.index
    sun_ret = log_return(sun_px)
    n50_ret = log_return(n50_px).reindex(calendar)
    nph_ret = log_return(nph_px).reindex(calendar)

    val_rows = {}
    with open(DATA_FINAL / "valuation_results_sun_pharma.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            val_rows.setdefault(r["drug_name"], []).append(r)

    def drug_value_base_usd(drug_name: str) -> float:
        total = 0.0
        for r in val_rows.get(drug_name, []):
            try:
                total += float(r["value_base_usd"])
            except (ValueError, KeyError):
                pass
        return total

    assumptions = {}
    with open(DATA_FINAL / "valuation_assumptions.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            assumptions[r["name"]] = float(r["base"])
    fx = assumptions["usd_inr_rate"]
    shares_outstanding = assumptions["sun_pharma_shares_outstanding"]

    processed = []
    dropped = []
    for ev in EVENTS:
        raw_ts = pd.Timestamp(ev["raw_date"])
        event_day = next_trading_day_strictly_after(calendar, raw_ts)
        if event_day is None:
            dropped.append({**ev, "drop_reason": "no trading day available after raw_date (too recent / beyond fetched price history)"})
            continue
        event_pos = calendar.get_indexer([event_day])[0]
        if event_pos + EST_WINDOW_START < 0:
            dropped.append({**ev, "drop_reason": "insufficient price history before event for the -250..-30 estimation window"})
            continue
        if event_pos + max(w[1] for w in CAR_WINDOWS.values()) >= len(calendar):
            dropped.append({**ev, "drop_reason": "insufficient price history after event for the CAR window"})
            continue
        proximity_reason = check_proximity_to_major_dates(calendar, event_day, logger)
        if proximity_reason:
            dropped.append({**ev, "drop_reason": proximity_reason, "event_day": event_day.date().isoformat()})
            continue
        processed.append({**ev, "event_day": event_day, "event_pos": event_pos})

    results = []
    for ev in processed:
        row = {
            "event_id": ev["event_id"], "docket_id": ev["docket_id"],
            "drug_names": "; ".join(ev["drug_names"]), "event_type": ev["event_type"],
            "raw_date": ev["raw_date"], "event_trading_day": ev["event_day"].date().isoformat(),
            "source": ev["source"], "source_type": ev["source_type"],
        }
        sun_price_on_event_day = float(sun_px.loc[ev["event_day"]])
        event_day_market_cap_inr = sun_price_on_event_day * shares_outstanding
        for bench_name, bench_ret in (("nifty50", n50_ret), ("niftypharma", nph_ret)):
            for win_name, window in CAR_WINDOWS.items():
                car, alpha, beta, n_est, resid_std, scar = market_model_car(sun_ret, bench_ret, calendar, ev["event_pos"], window)
                row[f"{win_name}_{bench_name}"] = car
                row[f"beta_{bench_name}"] = beta
                row[f"alpha_{bench_name}"] = alpha
                row[f"n_estimation_days_{bench_name}"] = n_est
                row[f"{win_name}_{bench_name}_scar"] = scar
                row[f"{win_name}_{bench_name}_individually_significant_5pct"] = bool(abs(scar) > 1.96) if not np.isnan(scar) else None
                impact_inr = car * event_day_market_cap_inr
                row[f"{win_name}_{bench_name}_impact_inr_crore"] = impact_inr / 1e7
        drug_value_usd = sum(drug_value_base_usd(d) for d in ev["drug_names"])
        row["phase5_drugs_value_base_usd"] = drug_value_usd
        row["phase5_drugs_value_base_inr_crore"] = drug_value_usd * fx / 1e7
        results.append(row)

    df = pd.DataFrame(results)

    def summarize(col: str) -> dict:
        vals = df[col].dropna().values
        if len(vals) < 2:
            return {"n": len(vals), "mean": float(vals.mean()) if len(vals) else None, "t_stat": None, "p_value": None}
        t_stat, p_value = stats.ttest_1samp(vals, 0.0)
        return {"n": len(vals), "mean": float(np.mean(vals)), "std": float(np.std(vals, ddof=1)), "t_stat": float(t_stat), "p_value": float(p_value)}

    agg_rows = []
    for bench_name in ("nifty50", "niftypharma"):
        for win_name in CAR_WINDOWS:
            s = summarize(f"{win_name}_{bench_name}")
            agg_rows.append({"benchmark": bench_name, "window": win_name, **s})
    agg_df = pd.DataFrame(agg_rows)

    n_used, n_dropped = len(processed), len(dropped)
    logger.info("Events: %d candidate, %d used, %d dropped", len(EVENTS), n_used, n_dropped)
    for d in dropped:
        logger.info("DROPPED %s: %s", d["event_id"], d["drop_reason"])
    logger.info("Aggregate stats:\n%s", agg_df.to_string())

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    plot_average_car(sun_ret, n50_ret, nph_ret, calendar, processed, logger)

    write_outputs(df, agg_df, dropped, n_used, n_dropped, logger)
    return 0


def plot_average_car(sun_ret, n50_ret, nph_ret, calendar, processed, logger) -> None:
    """CAR(d), for d in -10..+10, is the cumulative abnormal return from the
    start of this plotting window (day -10) through day d -- a running sum,
    so CAR(-10) = that single day's AR and CAR(+10) = the full-window total.
    This is purely for the chart; the actual CAR_0_1/CAR_m1_3 figures used
    in events_used/aggregate_stats are computed separately in
    market_model_car()."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rel_days = list(range(-10, 11))
    avg_car_by_day = {"nifty50": [], "niftypharma": []}
    for bench_name, bench_ret in (("nifty50", n50_ret), ("niftypharma", nph_ret)):
        per_event_running_car = []
        for ev in processed:
            est_start = ev["event_pos"] + EST_WINDOW_START
            est_end = ev["event_pos"] + EST_WINDOW_END
            y = sun_ret.iloc[est_start:est_end + 1].values
            x = bench_ret.iloc[est_start:est_end + 1].values
            mask = ~(np.isnan(y) | np.isnan(x))
            beta, alpha = np.polyfit(x[mask], y[mask], 1)
            running = []
            car = 0.0
            for d in rel_days:
                pos = ev["event_pos"] + d
                actual = sun_ret.iloc[pos]
                expected = alpha + beta * bench_ret.iloc[pos]
                if not (np.isnan(actual) or np.isnan(bench_ret.iloc[pos])):
                    car += actual - expected
                running.append(car)
            per_event_running_car.append(running)
        avg_car_by_day[bench_name] = list(np.mean(np.array(per_event_running_car), axis=0))

    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.axhline(0, color="#888888", linewidth=1, zorder=1)
    ax.axvline(0, color="#888888", linewidth=1, linestyle="--", zorder=1)
    ax.plot(rel_days, [v * 100 for v in avg_car_by_day["nifty50"]], marker="o", color="#2563EB", label="Benchmark: Nifty 50", linewidth=2)
    ax.plot(rel_days, [v * 100 for v in avg_car_by_day["niftypharma"]], marker="s", color="#DC2626", label="Benchmark: Nifty Pharma", linewidth=2)
    ax.set_xlabel("Trading days relative to event day (0)")
    ax.set_ylabel("Average cumulative abnormal return (%)")
    ax.set_title(f"Sun Pharma: average CAR around {len(processed)} ANDA litigation/approval events")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    out_path = CHARTS_DIR / "event_study_average_car_sun_pharma.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    logger.info("Wrote chart %s", out_path)


def write_outputs(df, agg_df, dropped, n_used, n_dropped, logger) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "events_used"
    if not df.empty:
        ws.append(list(df.columns))
        for _, r in df.iterrows():
            ws.append([r[c] for c in df.columns])

    ws2 = wb.create_sheet("aggregate_stats")
    ws2.append(list(agg_df.columns))
    for _, r in agg_df.iterrows():
        ws2.append([r[c] for c in agg_df.columns])

    ws3 = wb.create_sheet("events_dropped")
    drop_cols = ["event_id", "docket_id", "drug_names", "event_type", "raw_date", "drop_reason"]
    ws3.append(drop_cols)
    for d in dropped:
        ws3.append([("; ".join(d["drug_names"]) if c == "drug_names" else d.get(c, "")) for c in drop_cols])

    ws4 = wb.create_sheet("summary")
    ws4.append(["metric", "value"])
    ws4.append(["events_candidate_total", n_used + n_dropped])
    ws4.append(["events_used", n_used])
    ws4.append(["events_dropped", n_dropped])
    ws4.append(["sample_size_note", (
        "Fewer than 20 usable events -- this result is indicative, not statistically strong."
        if n_used < 20 else "n >= 20 usable events."
    )])

    xlsx_path = OUTPUTS / "event_study_results_sun_pharma.xlsx"
    xlsx_tmp = xlsx_path.with_name(xlsx_path.stem + ".tmp.xlsx")
    wb.save(xlsx_tmp)
    if not validate_xlsx(xlsx_tmp, logger):
        logger.error("xlsx validation failed -- not replacing existing file")
        xlsx_tmp.unlink()
        return
    xlsx_tmp.replace(xlsx_path)
    logger.info("Wrote %s", xlsx_path)


if __name__ == "__main__":
    sys.exit(main())
