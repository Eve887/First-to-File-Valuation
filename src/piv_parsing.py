"""
Parsing helpers for the FDA Paragraph IV Patent Certifications list.

Shared between the current-snapshot and historical-snapshot parsing stages.
Column layout confirmed by direct inspection of the 2026-10-27 Excel export:

    0  DRUG NAME
    1  DOSAGE FORM
    2  STRENGTH
    3  RLD/NDA                 (brand name + NDA number, newline-separated)
    4  DATE OF SUBMISSION       (datetime, string "M/D/YYYY", or literal "Pre-MMA")
    5  NUMBER OF ANDAs SUBMITTED
    6  180-DAY STATUS           (one or more of Eligible/Extinguished/Deferred/
                                  Non-Forfeiture, newline-separated; occasional
                                  free-text anomalies observed in production data)
    7  180-DAY DECISION POSTING DATE
    8  DATE OF FIRST APPLICANT APPROVAL
    9  DATE OF FIRST COMMERCIAL MARKETING BY FTF
    10 EXPIRATION DATE OF LAST QUALIFYING PATENT
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Optional

import pdfplumber
from dateutil import parser as dateutil_parser

EXPECTED_HEADER = [
    "DRUG NAME",
    "DOSAGE FORM",
    "STRENGTH",
    "RLD/NDA",
    "DATE OF SUBMISSION",
    "NUMBER OF ANDAS SUBMITTED",
    "180-DAY STATUS",
    "180-DAY DECISION POSTING DATE",
    "DATE OF FIRST APPLICANTAPPROVAL",
    "DATE OF FIRST COMMERCIAL MARKETING BY FTF",
    "EXPIRATION DATE OF LAST QUALIFYING PATENT",
]

STATUS_VOCAB = {"ELIGIBLE", "EXTINGUISHED", "DEFERRED", "NON-FORFEITURE"}

SALT_WORDS = {
    "HYDROCHLORIDE", "HCL", "SULFATE", "SODIUM", "POTASSIUM", "BESYLATE",
    "TARTRATE", "MALEATE", "SUCCINATE", "CITRATE", "MESYLATE", "PHOSPHATE",
    "ACETATE", "FUMARATE", "BROMIDE", "CHLORIDE", "DIHYDRATE", "MONOHYDRATE",
    "HEMIHYDRATE", "HYDROBROMIDE", "DISODIUM", "CALCIUM", "MAGNESIUM",
    "ANHYDROUS", "EXTENDED-RELEASE", "DELAYED-RELEASE",
}

NDA_RE = re.compile(r"^\d{4,7}$")


def clean_text(value) -> Optional[str]:
    if value is None:
        return None
    text = str(value).replace("_x000D_", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def is_blank_row(row: tuple) -> bool:
    return all(v is None for v in row)


def check_header(header_row: tuple, logger) -> bool:
    cleaned = [clean_text(v) or "" for v in header_row[: len(EXPECTED_HEADER)]]
    cleaned_upper = [c.upper() for c in cleaned]
    expected_upper = [e.upper() for e in EXPECTED_HEADER]
    if cleaned_upper != expected_upper:
        logger.warning(
            "Header mismatch — expected %s, got %s. Column positions may have "
            "shifted; verify before trusting parsed output.",
            expected_upper, cleaned_upper,
        )
        return False
    return True


def parse_rld_nda(raw) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Returns (rld_name, nda_number, raw_str). nda_number is None when the
    source genuinely omits it (observed in ~80 current rows, e.g. 'Pepcid')."""
    if raw is None:
        return None, None, None
    raw_str = str(raw).replace("_x000D_", " ")
    lines = [clean_text(l) for l in raw_str.split("\n")]
    lines = [l for l in lines if l]
    if not lines:
        return None, None, raw_str
    last = lines[-1]
    if NDA_RE.match(last):
        nda_number = last
        rld_name = clean_text(" ".join(lines[:-1])) if len(lines) > 1 else None
    else:
        nda_number = None
        rld_name = clean_text(" ".join(lines))
    return rld_name, nda_number, raw_str


def parse_date(raw, logger=None) -> tuple[Optional[str], bool]:
    """Returns (iso_date_or_None, is_pre_mma)."""
    if raw is None:
        return None, False
    if isinstance(raw, dt.datetime):
        return raw.date().isoformat(), False
    if isinstance(raw, dt.date):
        return raw.isoformat(), False
    text = clean_text(raw)
    if not text:
        return None, False
    if text.strip().upper() == "PRE-MMA":
        return None, True
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat(), False
        except ValueError:
            continue
    try:
        return dateutil_parser.parse(text, dayfirst=False).date().isoformat(), False
    except (ValueError, OverflowError):
        if logger:
            logger.warning("Could not parse date value %r — leaving blank", raw)
        return None, False


def raw_preserve(value) -> Optional[str]:
    """Like clean_text but keeps internal newlines, so multi-value cells
    (e.g. one decision date per status-change event) aren't collapsed."""
    if value is None:
        return None
    text = str(value).replace("_x000D_", " ")
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = text.strip()
    return text or None


def _normalize_single_status_tag(tag: str) -> str:
    key = tag.upper().strip()
    key = "NON-FORFEITURE" if key in {"NON-FORFEITURE", "NON FORFEITURE"} else key
    return key


def parse_status_decision_pairs(status_raw, decision_raw, logger=None) -> tuple[str, Optional[str], bool]:
    """Status and decision-posting-date lines are positionally paired (one
    decision event per line) in the source data. Returns
    (paired_str, latest_decision_date_iso, could_not_pair_flag)."""
    if status_raw is None or decision_raw is None:
        return "", None, False

    status_lines = [clean_text(p) for p in str(status_raw).replace("_x000D_", " ").split("\n")]
    status_lines = [p for p in status_lines if p]
    decision_lines = [clean_text(p) for p in str(decision_raw).replace("_x000D_", " ").split("\n")]
    decision_lines = [p for p in decision_lines if p]

    if not status_lines or not decision_lines:
        return "", None, False

    if len(status_lines) != len(decision_lines):
        if logger:
            logger.warning(
                "Status/decision-date line counts differ (%d vs %d) for status=%r decision=%r "
                "— cannot pair, preserving raw only",
                len(status_lines), len(decision_lines), status_raw, decision_raw,
            )
        return "", None, True

    pairs = []
    for s, d in zip(status_lines, decision_lines):
        d_iso, _ = parse_date(d, logger)
        pairs.append((_normalize_single_status_tag(s), d_iso))

    paired_str = ";".join(f"{k}:{v}" for k, v in pairs if v)
    dated = [v for _, v in pairs if v]
    latest = max(dated) if dated else None
    return paired_str, latest, False


def normalize_status(raw) -> tuple[str, bool]:
    """Returns (';'-joined canonical/raw tags, anomaly_flag)."""
    if raw is None:
        return "", False
    text = str(raw).replace("_x000D_", " ")
    parts = [clean_text(p) for p in re.split(r"[\n]+", text)]
    parts = [p for p in parts if p]
    tags: list[str] = []
    anomaly = False
    for p in parts:
        key = p.upper().replace(" ", "-") if p.upper() in {"NON-FORFEITURE", "NON FORFEITURE"} else p.upper()
        key = "NON-FORFEITURE" if key in {"NON-FORFEITURE", "NON FORFEITURE"} else key
        if key in STATUS_VOCAB:
            if key not in tags:
                tags.append(key)
        else:
            anomaly = True
            if p not in tags:
                tags.append(p)
    return ";".join(tags), anomaly


def build_match_key(drug_name: Optional[str]) -> Optional[str]:
    """Heuristic ingredient match key: uppercase, whitespace-collapsed, with
    common salt/release-modifier suffix words stripped per comma/AND-separated
    segment. Intentionally conservative — refine once Phase 3 reveals how
    court-filing drug names actually diverge from this list's naming."""
    if not drug_name:
        return None
    text = drug_name.upper().strip()
    segments = re.split(r",| AND ", text)
    cleaned_segments = []
    for seg in segments:
        tokens = seg.split()
        while tokens and tokens[-1] in SALT_WORDS:
            tokens.pop()
        cleaned = " ".join(tokens).strip()
        if cleaned:
            cleaned_segments.append(cleaned)
    return " + ".join(cleaned_segments) if cleaned_segments else text


def extract_snapshot_date(title_row_first_cell) -> Optional[str]:
    """FDA's Excel title row reads like '10/27/2026 Paragraph IV List Updates (Public)'."""
    text = clean_text(title_row_first_cell)
    if not text:
        return None
    m = re.search(r"(\d{1,2}/\d{1,2}/\d{4})", text)
    if not m:
        return None
    iso, _ = parse_date(m.group(1))
    return iso


def extract_snapshot_date_from_pdf_text(first_page_text: Optional[str]) -> Optional[str]:
    """FDA's PDF title page reads like 'Paragraph IV Certifications List\nOctober 27, 2026\n...'."""
    if not first_page_text:
        return None
    for line in first_page_text.splitlines()[:5]:
        line = line.strip()
        if not line:
            continue
        try:
            return dateutil_parser.parse(line, fuzzy=False).date().isoformat()
        except (ValueError, OverflowError):
            continue
    return None


def extract_pdf_table_rows(pdf_path, logger=None) -> tuple[Optional[str], list[tuple]]:
    """Extracts the Paragraph IV table from a PDF export, skipping the header
    row repeated on every page and any fully-blank rows. Returns
    (snapshot_date, raw_row_tuples) where each tuple has the same 11-column
    positional layout as the Excel export, so parse_row() handles both."""
    snapshot_date = None
    raw_rows: list[tuple] = []
    header_checked = False

    with pdfplumber.open(pdf_path) as pdf:
        if pdf.pages:
            snapshot_date = extract_snapshot_date_from_pdf_text(pdf.pages[0].extract_text())
        for page in pdf.pages:
            for table in page.extract_tables():
                for row in table:
                    if row is None:
                        continue
                    cleaned = tuple(c if c not in (None, "") else None for c in row)
                    if all(c is None for c in cleaned):
                        continue
                    first_cell = clean_text(cleaned[0]) or ""
                    if first_cell.upper() == "DRUG NAME":
                        if not header_checked:
                            check_header(cleaned, logger or _NullLogger())
                            header_checked = True
                        continue
                    # Footnote/legend lines (e.g. "* ANDA withdrawn or exclusivity
                    # relinquished") occasionally render as a pseudo-row with every
                    # other column blank — not a real drug record, so drop it.
                    if first_cell.startswith("*") and all(c is None for c in cleaned[1:]):
                        if logger:
                            logger.info("Dropping footnote/legend pseudo-row from PDF table: %r", first_cell)
                        continue
                    raw_rows.append(cleaned)

    if not snapshot_date and logger:
        logger.warning("Could not extract snapshot date from PDF title page %s", pdf_path)
    return snapshot_date, raw_rows


class _NullLogger:
    def warning(self, *args, **kwargs):
        pass


@dataclass
class ParsedRow:
    drug_name: Optional[str]
    dosage_form: Optional[str]
    strength: Optional[str]
    rld_name: Optional[str]
    nda_number: Optional[str]
    rld_nda_raw: Optional[str]
    date_of_submission: Optional[str]
    date_of_submission_raw: Optional[str]
    pre_mma: bool
    num_andas_submitted: Optional[int]
    status_tags: str
    status_raw: Optional[str]
    status_anomaly: bool
    status_decision_pairs: str
    decision_posting_date: Optional[str]
    decision_posting_date_raw: Optional[str]
    first_applicant_approval_date: Optional[str]
    first_applicant_approval_date_raw: Optional[str]
    first_commercial_marketing_date: Optional[str]
    first_commercial_marketing_date_raw: Optional[str]
    last_qualifying_patent_expiration: Optional[str]
    last_qualifying_patent_expiration_raw: Optional[str]
    date_fields_multivalue: str
    row_id: str = field(default="")
    row_id_fallback: bool = field(default=False)
    drug_match_key: Optional[str] = field(default=None)


def parse_row(row: tuple, row_index: int, logger=None) -> ParsedRow:
    drug_name = clean_text(row[0])
    dosage_form = clean_text(row[1])
    strength = clean_text(row[2])
    rld_name, nda_number, rld_nda_raw = parse_rld_nda(row[3])
    date_of_submission, pre_mma = parse_date(row[4], logger)
    date_of_submission_raw = clean_text(row[4])
    try:
        num_andas = int(row[5]) if row[5] is not None else None
    except (ValueError, TypeError):
        num_andas = None
    status_tags, status_anomaly = normalize_status(row[6])
    status_raw = clean_text(row[6])

    status_decision_pairs, decision_from_pairs, decision_unpairable = parse_status_decision_pairs(
        row[6], row[7], logger
    )
    decision_posting_date_raw = raw_preserve(row[7])
    decision_lines = [l for l in (decision_posting_date_raw or "").split("\n") if l]
    if decision_from_pairs is not None:
        decision_posting_date = decision_from_pairs
    elif len(decision_lines) <= 1:
        decision_posting_date, _ = parse_date(row[7], logger)
    else:
        decision_posting_date = None

    first_applicant_approval_date_raw = raw_preserve(row[8])
    first_commercial_marketing_date_raw = raw_preserve(row[9])
    last_qualifying_patent_expiration_raw = raw_preserve(row[10])

    def _single_or_none(raw_value_str: Optional[str], original_cell):
        lines = [l for l in (raw_value_str or "").split("\n") if l]
        if len(lines) <= 1:
            parsed, _ = parse_date(original_cell, logger)
            return parsed
        return None

    first_applicant_approval_date = _single_or_none(first_applicant_approval_date_raw, row[8])
    first_commercial_marketing_date = _single_or_none(first_commercial_marketing_date_raw, row[9])
    last_qualifying_patent_expiration = _single_or_none(last_qualifying_patent_expiration_raw, row[10])

    multivalue_fields = []
    if decision_unpairable and len(decision_lines) > 1:
        multivalue_fields.append("decision_posting_date")
    if len([l for l in (first_applicant_approval_date_raw or "").split("\n") if l]) > 1:
        multivalue_fields.append("first_applicant_approval_date")
    if len([l for l in (first_commercial_marketing_date_raw or "").split("\n") if l]) > 1:
        multivalue_fields.append("first_commercial_marketing_date")
    if len([l for l in (last_qualifying_patent_expiration_raw or "").split("\n") if l]) > 1:
        multivalue_fields.append("last_qualifying_patent_expiration")
    date_fields_multivalue = ",".join(multivalue_fields)

    row_id_fallback = nda_number is None
    # rld_name is included because FDA sometimes lists multiple RLD trade names
    # (e.g. OTC vs Rx variants, or "Zepbound" vs "Zepbound (Autoinjector)") under
    # the same drug/dosage-form/strength/NDA combination — without it, those
    # genuinely distinct rows collide onto the same row_id.
    row_id_parts = [
        drug_name or "UNKNOWN_DRUG",
        dosage_form or "UNKNOWN_FORM",
        strength or "UNKNOWN_STRENGTH",
        nda_number or f"NO_NDA_ROW{row_index}",
        rld_name or "UNKNOWN_RLD",
    ]
    row_id = "|".join(row_id_parts)

    return ParsedRow(
        drug_name=drug_name,
        dosage_form=dosage_form,
        strength=strength,
        rld_name=rld_name,
        nda_number=nda_number,
        rld_nda_raw=rld_nda_raw,
        date_of_submission=date_of_submission,
        date_of_submission_raw=date_of_submission_raw,
        pre_mma=pre_mma,
        num_andas_submitted=num_andas,
        status_tags=status_tags,
        status_raw=status_raw,
        status_anomaly=status_anomaly,
        status_decision_pairs=status_decision_pairs,
        decision_posting_date=decision_posting_date,
        decision_posting_date_raw=decision_posting_date_raw,
        first_applicant_approval_date=first_applicant_approval_date,
        first_applicant_approval_date_raw=first_applicant_approval_date_raw,
        first_commercial_marketing_date=first_commercial_marketing_date,
        first_commercial_marketing_date_raw=first_commercial_marketing_date_raw,
        last_qualifying_patent_expiration=last_qualifying_patent_expiration,
        last_qualifying_patent_expiration_raw=last_qualifying_patent_expiration_raw,
        date_fields_multivalue=date_fields_multivalue,
        row_id=row_id,
        row_id_fallback=row_id_fallback,
        drug_match_key=build_match_key(drug_name),
    )
