"""External CSV loader and validator for governorate datasets.

Handles both the default 27-governorate file and arbitrary user-uploaded CSVs.
Header names are normalized to lowercase, optional columns (id, region) fall
back to safe defaults, and every coordinate pair is checked for finiteness and
WGS-84 bounds before entering solver state.
"""

import csv
import io
import math
import re
from pathlib import Path

from app.models import Governorate

REQUIRED_COLUMNS = ("governorate", "capital", "latitude", "longitude")
MIN_CITIES = 3


def _normalize_id(raw_id: str) -> str:
    """Convert an arbitrary label or governorate name into a lowercase slug ID."""
    slug = re.sub(r"[^a-z0-9]+", "_", raw_id.strip().lower()).strip("_")
    return slug


def parse_governorates_csv_bytes(raw_bytes: bytes) -> list[Governorate]:
    """Parse and validate governorate rows from UTF-8 CSV bytes.

    Decodes with utf-8-sig so Excel-exported files with a leading BOM parse
    cleanly. Skips completely blank lines, rejects duplicate normalized IDs,
    validates finite coordinates within [-90, 90] and [-180, 180], and checks
    that at least MIN_CITIES (3) valid cities remain.
    """
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be valid UTF-8 encoded text") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("Missing required columns: CSV header is empty")

    # Match headers case-insensitively after trimming surrounding whitespace.
    normalized_fields = {name.strip().lower(): name for name in reader.fieldnames if name}
    missing = [col for col in REQUIRED_COLUMNS if col not in normalized_fields]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    governorates: list[Governorate] = []
    seen_ids: set[str] = set()

    # Row numbers start at 2 in error messages because line 1 holds the CSV header.
    for row_num, raw_row in enumerate(reader, start=2):
        row = {
            k.strip().lower(): (v.strip() if v is not None else "")
            for k, v in raw_row.items()
            if k is not None
        }
        if not any(row.values()):
            continue

        gov_name = row.get("governorate", "")
        capital = row.get("capital", "")
        if not gov_name or not capital:
            raise ValueError(f"Row {row_num}: governorate and capital must be non-empty")

        # Derive a slug ID from the governorate name whenever 'id' is omitted.
        raw_id = row.get("id", "") or gov_name
        gov_id = _normalize_id(raw_id)
        if not gov_id:
            raise ValueError(f"Row {row_num}: invalid empty governorate ID")
        if gov_id in seen_ids:
            raise ValueError(f"Duplicate governorate ID '{gov_id}' at row {row_num}")
        seen_ids.add(gov_id)

        region = row.get("region", "") or "Custom"

        try:
            lat = float(row["latitude"])
            lon = float(row["longitude"])
        except ValueError as exc:
            raise ValueError(
                f"Row {row_num} ({gov_name}): latitude and longitude must be numeric"
            ) from exc

        # Reject NaN, +/-inf, and coordinates outside geographic latitude/longitude limits.
        if not (math.isfinite(lat) and -90.0 <= lat <= 90.0):
            raise ValueError(f"Row {row_num} ({gov_name}): latitude {lat} out of range [-90, 90]")
        if not (math.isfinite(lon) and -180.0 <= lon <= 180.0):
            raise ValueError(
                f"Row {row_num} ({gov_name}): longitude {lon} out of range [-180, 180]"
            )

        governorates.append(
            Governorate(
                id=gov_id,
                governorate=gov_name,
                capital=capital,
                region=region,
                latitude=lat,
                longitude=lon,
            )
        )

    if len(governorates) < MIN_CITIES:
        raise ValueError(
            f"Dataset must contain at least {MIN_CITIES} governorates, got {len(governorates)}"
        )

    return governorates


def load_governorates_from_csv(path: Path | str) -> list[Governorate]:
    """Load and validate governorates from a CSV file on disk."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Governorate CSV not found: {csv_path}")
    return parse_governorates_csv_bytes(csv_path.read_bytes())
