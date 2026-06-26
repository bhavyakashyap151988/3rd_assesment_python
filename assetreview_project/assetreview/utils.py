"""
utils.py
---------
Shared helpers for parsing and validating manifest rows. Centralized here
so the preview-table view and the AJAX validation endpoint apply exactly
the same rules (no duplicated business logic in templates or views).
"""

import csv
import io
import json
import re
import uuid

from django.conf import settings

VALID_ASSET_TYPES = {"image", "video", "css", "js", "csv"}
ASSET_CODE_PATTERN = re.compile(r"^A-\d{3}$")

# Filter values accepted for the `asset_filter` cookie.
VALID_FILTERS = {"all", "valid", "warning", "rejected"}


def validate_row(row):
    """
    Validates a single manifest row (a dict). Never raises - always
    returns a status string so a single malformed row cannot crash the
    request.

    Returns one of: "valid", "warning", "rejected", plus a list of
    human-readable reasons.
    """
    reasons = []

    asset_code = (row.get("asset_code") or "").strip()
    asset_type = (row.get("asset_type") or "").strip().lower()
    filename = (row.get("filename") or "").strip()
    day_no_raw = (row.get("day_no") or "").strip()

    if not ASSET_CODE_PATTERN.match(asset_code):
        reasons.append(f"Invalid asset_code '{asset_code}' (expected format A-001).")

    if asset_type not in VALID_ASSET_TYPES:
        reasons.append(f"Invalid asset_type '{asset_type}'.")

    if not filename:
        reasons.append("filename is blank.")

    day_no = None
    try:
        day_no = int(day_no_raw)
    except (TypeError, ValueError):
        reasons.append(f"day_no '{day_no_raw}' is not a valid integer.")

    if reasons:
        return "rejected", reasons

    if day_no is not None and day_no > 30:
        return "warning", [f"day_no {day_no} is beyond Day 30."]

    if day_no is None or day_no < 1 or day_no > 40:
        return "rejected", [f"day_no {day_no} is out of allowed range [1-40]."]

    return "valid", []


def parse_manifest_rows(file_obj):
    """
    Safely parses an uploaded CSV file object into a list of dicts, each
    annotated with a 'status' and 'reasons' key. Malformed rows (wrong
    column count, blank lines, etc.) are recorded as 'rejected' rather
    than raising - so one bad line never crashes the whole preview.
    """
    file_obj.seek(0)
    raw = file_obj.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig", errors="replace")

    reader = csv.DictReader(io.StringIO(raw))
    rows = []
    for line_no, raw_row in enumerate(reader, start=2):  # header = line 1
        # DictReader puts unexpected extra columns under the None key and
        # leaves missing columns as None - normalize both cases instead
        # of letting them propagate as crashes.
        row = {k: (v if v is not None else "") for k, v in raw_row.items() if k is not None}

        try:
            status, reasons = validate_row(row)
        except Exception as exc:  # belt-and-braces: never let one row 500 the page
            status, reasons = "rejected", [f"Unexpected parsing error: {exc}"]

        rows.append({
            "line_no": line_no,
            "asset_code": row.get("asset_code", ""),
            "day_no": row.get("day_no", ""),
            "asset_type": row.get("asset_type", ""),
            "filename": row.get("filename", ""),
            "status": status,
            "reasons": reasons,
        })
    return rows


def save_preview_data(rows):
    """
    Persists parsed preview rows to a temporary JSON file (NOT a database)
    and returns a token identifying that file, so the review page can be
    reloaded/filtered without re-uploading the CSV.
    """
    settings.PREVIEW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    path = settings.PREVIEW_DATA_DIR / f"{token}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    return token


def load_preview_data(token):
    """Loads previously parsed rows back from their temp JSON file.
    Returns an empty list if the token is invalid/expired/missing."""
    if not token:
        return []
    # Guard against path traversal - token must be a plain hex uuid.
    if not re.match(r"^[0-9a-f]{32}$", token):
        return []
    path = settings.PREVIEW_DATA_DIR / f"{token}.json"
    if not path.is_file():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def filter_rows(rows, filter_value):
    """Applies the asset_filter cookie value to the row list."""
    if filter_value not in VALID_FILTERS or filter_value == "all":
        return rows
    return [r for r in rows if r["status"] == filter_value]
