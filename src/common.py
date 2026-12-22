"""Shared helpers for the FDA Paragraph IV ingestion pipeline (Phase 1)."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = PROJECT_ROOT / "data" / "raw"
DATA_INTERIM = PROJECT_ROOT / "data" / "interim"
DATA_FINAL = PROJECT_ROOT / "data" / "final"
OUTPUTS = PROJECT_ROOT / "outputs"
LOGS_DIR = PROJECT_ROOT / "data" / "interim" / "logs"

CONNECT_TIMEOUT = 15
READ_TIMEOUT = 60
MAX_RETRIES = 4
BACKOFF_BASE = 2.0
USER_AGENT = (
    "first-to-file-valuation-research-bot/0.1 "
    "(contact: sanskrutipatilc10@gmail.com; public-data research, low volume)"
)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def setup_logging(stage_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(stage_name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)
    logger.addHandler(stream_handler)

    file_handler = logging.FileHandler(LOGS_DIR / f"{stage_name}.log", encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    return logger


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class FetchEvidence:
    original_url: str
    local_path: str
    retrieval_timestamp_utc: str
    http_status: int
    content_type: Optional[str]
    content_length: Optional[int]
    sha256: str
    referrer: Optional[str] = None


def write_evidence_sidecar(evidence: FetchEvidence) -> Path:
    sidecar_path = Path(evidence.local_path).with_suffix(Path(evidence.local_path).suffix + ".meta.json")
    tmp_path = sidecar_path.with_suffix(sidecar_path.suffix + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(asdict(evidence), f, indent=2)
    tmp_path.replace(sidecar_path)
    return sidecar_path


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp_path.replace(path)


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default


def fetch_with_retries(
    session: requests.Session,
    url: str,
    logger: logging.Logger,
    max_retries: int = MAX_RETRIES,
) -> requests.Response:
    """GET a URL with bounded retries, exponential backoff, and Retry-After support.

    Raises the last exception/HTTPError if all retries are exhausted.
    """
    last_exc: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = session.get(
                url,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
                allow_redirects=True,
            )
            if resp.status_code in RETRYABLE_STATUS:
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after else BACKOFF_BASE ** attempt
                logger.warning(
                    "Attempt %d/%d: HTTP %d from %s, waiting %.1fs before retry",
                    attempt, max_retries, resp.status_code, url, wait,
                )
                if attempt == max_retries:
                    resp.raise_for_status()
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_exc = exc
            wait = BACKOFF_BASE ** attempt
            logger.warning(
                "Attempt %d/%d: %s fetching %s, waiting %.1fs before retry",
                attempt, max_retries, type(exc).__name__, url, wait,
            )
            if attempt == max_retries:
                raise
            time.sleep(wait)
    if last_exc:
        raise last_exc
    raise RuntimeError(f"Failed to fetch {url} after {max_retries} attempts")


def validate_xlsx(path: Path, logger: logging.Logger) -> bool:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, read_only=True)
        sheet_names = wb.sheetnames
        wb.close()
        logger.info("Validated %s as a real XLSX workbook (sheets: %s)", path.name, sheet_names)
        return True
    except Exception as exc:  # noqa: BLE001 - any failure means "not a valid xlsx"
        logger.error("XLSX validation failed for %s: %s", path.name, exc)
        return False


def validate_pdf(path: Path, logger: logging.Logger) -> bool:
    """Checks both the header signature and a trailing %%EOF marker. The
    header alone isn't enough — a truncated download (observed on a Wayback
    Machine capture that cuts off at exactly 1 MiB) still starts with a valid
    %PDF- header but is missing everything after the cut point."""
    with open(path, "rb") as f:
        header = f.read(5)
        f.seek(max(0, path.stat().st_size - 1024))
        tail = f.read()

    if header != b"%PDF-":
        logger.error("PDF signature check failed for %s (got %r)", path.name, header)
        return False

    if b"%%EOF" not in tail:
        logger.error(
            "%s has a valid PDF header but no %%%%EOF trailer in its last 1KB — "
            "likely a truncated download (size=%d bytes)",
            path.name, path.stat().st_size,
        )
        return False

    logger.info("Validated %s has a real PDF signature and trailer", path.name)
    return True


def _read_windows_persisted_user_env_var(name: str) -> Optional[str]:
    """A `setx`-style persisted User environment variable only reaches NEW
    processes started after it was set — it does not appear in os.environ
    for a process (like this one) that was already running. Reading it
    straight from the registry works regardless of when the current
    process started."""
    try:
        import winreg
    except ImportError:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return value.strip() if value else None
    except FileNotFoundError:
        return None
    except OSError:
        return None


def get_courtlistener_token() -> Optional[str]:
    """Reads the CourtListener API token from COURTLISTENER_API_TOKEN (current
    process env, then the Windows-persisted User env var as a fallback —
    see _read_windows_persisted_user_env_var), falling back to a local
    gitignored file (.secrets/courtlistener_token.txt) so the token never has
    to be pasted into a chat or committed to version control."""
    token = os.environ.get("COURTLISTENER_API_TOKEN")
    if token and token.strip():
        return token.strip()

    token = _read_windows_persisted_user_env_var("COURTLISTENER_API_TOKEN")
    if token:
        return token

    secrets_path = PROJECT_ROOT / ".secrets" / "courtlistener_token.txt"
    if secrets_path.exists():
        text = secrets_path.read_text(encoding="utf-8").strip()
        if text:
            return text
    return None


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session
