"""
Phase 7, part 1: charts for docs/report.md.

Three charts (the 4th, the event-study average-CAR chart, already exists
from Phase 6 at outputs/charts/event_study_average_car_sun_pharma.png and
is not regenerated here):

  - value_by_drug_sun_pharma.png: low/base/high value per countable drug
    (the 5 rows with a nonzero Phase 5 value, excluding upper-limit-only
    rows -- see data/final/valuation_results_sun_pharma.csv).
  - value_by_launch_year_sun_pharma.png: the same 5 rows' base value,
    grouped by the launch year actually used in years_to_launch_basis.
  - link_funnel_sun_pharma.png: the 54->21 ftf_links.csv row-count funnel,
    per docs/decision_log.md's full multi-pass history (summarized into its
    major stages -- see the script's FUNNEL_STAGES comment for exactly which
    decision_log.md entries each stage corresponds to).

All three read directly from data/final/*.csv at runtime (nothing
hardcoded except the funnel stage counts, which are a summary of several
historical decision_log.md entries rather than something derivable from a
single current file -- see FUNNEL_STAGES).

Usage:
    python src/22_phase7_charts.py
"""
from __future__ import annotations

import csv
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from common import DATA_FINAL, OUTPUTS, setup_logging

STAGE = "22_phase7_charts"
CHARTS_DIR = OUTPUTS / "charts"

# Summarized from docs/decision_log.md's full history (2026-11-28/29 entries):
#   54 -- first automated ftf_links.csv (10_build_ftf_links.py v1), before
#         any complaint-text or identity-evidence check.
#   52 -- after fixing a stopword-collision bug (generic corporate words
#         like "HEALTH" caused cross-company false matches, e.g. Abaloparatide/
#         "RADIUS HEALTH" vs. unrelated "BAUSCH HEALTH").
#   25 -- after rewriting 09_match_piv_to_cases.py to require independent
#         drug-identity evidence (complaint text, docket entry description,
#         or a cited Orange Book patent number) at candidate-generation
#         time, not just company-name overlap + filing-date proximity.
#   24 -- after removing one further row (Synjardy XR) whose only evidence
#         was an Orange-Book patent number not specific to that product.
#   21 -- after fixing 11_verify_links_with_complaints.py to require a
#         brand-name or NDA-number match, not a bare shared ingredient name
#         (this caught 3 more false matches: Tazarotene/Arazlo vs. the
#         unrelated Duobrii combination product, and both Ozempic/Rybelsus
#         rows that had actually matched a Wegovy lawsuit).
FUNNEL_STAGES = [
    (54, "Automated candidates\n(company name + filing-date gap only)"),
    (52, "After fixing a stopword\ncollision bug (e.g. \"HEALTH\")"),
    (25, "After requiring independent\ndrug-identity evidence"),
    (24, "After removing 1 row with\nonly non-specific patent evidence"),
    (21, "After requiring brand/NDA match,\nnot bare ingredient name (final)"),
]


def chart_value_by_drug(logger) -> None:
    with open(DATA_FINAL / "valuation_results_sun_pharma.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    countable = [r for r in rows if (r.get("value_is_upper_limit") or "NO").strip().upper() != "YES"]

    def to_f(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None

    plotted = []
    for r in countable:
        base = to_f(r.get("value_base_usd"))
        if base and base > 0:
            plotted.append((r["drug_name"], to_f(r["value_low_usd"]), base, to_f(r["value_high_usd"])))
    plotted.sort(key=lambda t: t[2])

    names = [p[0] for p in plotted]
    lows = [p[1] / 1e6 for p in plotted]
    bases = [p[2] / 1e6 for p in plotted]
    highs = [p[3] / 1e6 for p in plotted]

    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    y = range(len(names))
    ax.barh(y, [h - l for h, l in zip(highs, lows)], left=lows, color="#BFDBFE", edgecolor="none", label="Low-high range", zorder=1)
    ax.scatter(bases, y, color="#1E3A8A", zorder=3, s=60, label="Base value")
    for yi, (lo, ba, hi) in enumerate(zip(lows, bases, highs)):
        ax.text(hi + 0.4, yi, f"${ba:,.1f}M", va="center", fontsize=9, color="#1E3A8A")
    ax.set_yticks(list(y))
    ax.set_yticklabels(names)
    ax.set_xlabel("Modeled value, present value (USD millions)")
    ax.set_title("Sun Pharma: 180-day exclusivity value by drug (low / base / high)")
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    path = CHARTS_DIR / "value_by_drug_sun_pharma.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    logger.info("Wrote %s", path)


def chart_value_by_launch_year(logger) -> None:
    with open(DATA_FINAL / "valuation_results_sun_pharma.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    countable = [r for r in rows if (r.get("value_is_upper_limit") or "NO").strip().upper() != "YES"]

    def to_f(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None

    by_year = {}
    for r in countable:
        base = to_f(r.get("value_base_usd"))
        if not base or base <= 0:
            continue
        m = re.search(r"(\d{4})-\d{2}-\d{2}", r.get("years_to_launch_basis", ""))
        year = m.group(1) if m else "unknown"
        by_year.setdefault(year, []).append((r["drug_name"], base))

    years = sorted(by_year.keys())
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    colors = plt.cm.Blues(np.linspace(0.4, 0.9, max(len(years), 1)))
    bottoms = {y: 0.0 for y in years}
    for color_idx, year in enumerate(years):
        for drug, base in by_year[year]:
            ax.bar(year, base / 1e6, bottom=bottoms[year], color=colors[color_idx], edgecolor="white")
            ax.text(year, bottoms[year] + base / 1e6 / 2, drug, ha="center", va="center", fontsize=7.5, rotation=0)
            bottoms[year] += base / 1e6
    ax.set_xlabel("Expected generic launch year (basis: settlement/patent-expiry date used in years_to_launch)")
    ax.set_ylabel("Modeled base value (USD millions)")
    ax.set_title("Sun Pharma: 180-day exclusivity value by expected launch year")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path = CHARTS_DIR / "value_by_launch_year_sun_pharma.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    logger.info("Wrote %s", path)


def chart_link_funnel(logger) -> None:
    with open(DATA_FINAL / "ftf_links.csv", newline="", encoding="utf-8") as f:
        final_rows = [r for r in csv.DictReader(f) if r["company"] == "Sun Pharma"]
    actual_final_count = len(final_rows)
    if actual_final_count != FUNNEL_STAGES[-1][0]:
        logger.error(
            "ftf_links.csv has %d Sun Pharma rows, but FUNNEL_STAGES' final stage says %d -- "
            "the hardcoded funnel history is now stale and must be updated before this chart is trustworthy",
            actual_final_count, FUNNEL_STAGES[-1][0],
        )
        raise SystemExit(1)

    counts = [s[0] for s in FUNNEL_STAGES]
    labels = [s[1] for s in FUNNEL_STAGES]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    y = list(range(len(counts)))[::-1]
    max_count = max(counts)
    for yi, count, label in zip(y, counts, labels):
        width = count / max_count
        ax.barh(yi, width, height=0.6, color="#2563EB", left=(1 - width) / 2)
        ax.text(0.5, yi, f"{count}", ha="center", va="center", color="white", fontsize=12, fontweight="bold")
        ax.text(1.03, yi, label, ha="left", va="center", fontsize=8.5)
    ax.set_xlim(0, 2.0)
    ax.set_yticks([])
    ax.set_xticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title("Sun Pharma: automated candidates to verified first-to-file links")
    fig.tight_layout()
    path = CHARTS_DIR / "link_funnel_sun_pharma.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    logger.info("Wrote %s (final-stage count %d verified against ftf_links.csv)", path, actual_final_count)


def main() -> int:
    logger = setup_logging(STAGE)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    chart_value_by_drug(logger)
    chart_value_by_launch_year(logger)
    chart_link_funnel(logger)
    return 0


if __name__ == "__main__":
    sys.exit(main())
