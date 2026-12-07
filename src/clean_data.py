"""Phase 1: Load and clean all sheets from the Movie Buddy Excel dataset."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EXCEL_PATH = ROOT_DIR / "Data" / "movie_buddy_starter_3000 (1).xlsx"
PROCESSED_DIR = ROOT_DIR / "Data" / "processed"

INT_FIELDS = {"release_year", "runtime_min", "seasons", "episodes", "vote_count"}
FLOAT_FIELDS = {"binge_hours", "rating", "popularity"}
BOOL_FIELDS = {"free_to_watch", "has_plot"}
MULTI_VALUE_FIELDS = {
    "genres",
    "keywords",
    "mood",
    "themes",
    "watch_with",
    "content_notes",
    "streaming_in",
    "director_or_creator",
    "top_cast",
}


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _parse_int(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(float(value))


def _parse_float(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    return round(float(value), 4)


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    s = _clean_str(value).lower()
    return s in {"1", "true", "yes"}


def _normalize_certificate(value: Any) -> str:
    cert = _clean_str(value)
    if not cert:
        return "Unknown"
    if cert in {"UA", "U/A"}:
        return "UA"
    return cert


def _normalize_multi_value(value: Any) -> list[str]:
    raw = _clean_str(value)
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def _read_sheet_dicts(ws: openpyxl.worksheet.worksheet.Worksheet) -> list[dict[str, Any]]:
    rows_iter = ws.iter_rows(values_only=True)
    headers_raw = next(rows_iter, None)
    if not headers_raw:
        return []
    headers = [_clean_str(h) for h in headers_raw]
    records: list[dict[str, Any]] = []
    for row in rows_iter:
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        record = {
            headers[i]: (row[i] if i < len(row) else None)
            for i in range(len(headers))
            if headers[i]
        }
        records.append(record)
    return records


def clean_titles(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for row in raw_rows:
        item: dict[str, Any] = {}
        for key, val in row.items():
            if key in INT_FIELDS:
                item[key] = _parse_int(val)
            elif key in FLOAT_FIELDS:
                item[key] = _parse_float(val)
            elif key in BOOL_FIELDS:
                item[key] = _parse_bool(val)
            elif key == "certification_in":
                item[key] = _normalize_certificate(val)
            elif key in MULTI_VALUE_FIELDS:
                parts = _normalize_multi_value(val)
                item[key] = ", ".join(parts)
                item[f"{key}_list"] = parts
            else:
                item[key] = _clean_str(val)
        cleaned.append(item)
    return cleaned


def clean_where_to_watch(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for row in raw_rows:
        cleaned.append(
            {
                "title_id": _clean_str(row.get("title_id")),
                "title": _clean_str(row.get("title")),
                "platform": _clean_str(row.get("platform")),
                "platform_group": _clean_str(row.get("platform_group"))
                or _clean_str(row.get("platform")),
                "access_type": _clean_str(row.get("access_type")),
                "region": _clean_str(row.get("region")) or "IN",
                "as_of": _clean_str(row.get("as_of")),
            }
        )
    return cleaned


def build_availability_index(
    titles: list[dict[str, Any]],
    where_to_watch: list[dict[str, Any]],
) -> dict[str, list[dict[str, str]]]:
    index: dict[str, list[dict[str, str]]] = {t["title_id"]: [] for t in titles}
    for row in where_to_watch:
        tid = row["title_id"]
        entry = {
            "platform_group": row["platform_group"],
            "platform": row["platform"],
            "access_type": row["access_type"],
            "region": row["region"],
            "as_of": row["as_of"],
        }
        index.setdefault(tid, []).append(entry)
    return index


def run_cleaning(
    excel_path: Path = DEFAULT_EXCEL_PATH,
    output_dir: Path = PROCESSED_DIR,
) -> dict[str, int]:
    """Load all 4 sheets, clean per Data Dictionary, and save to Data/processed/."""
    if not excel_path.is_file():
        raise FileNotFoundError(f"Excel dataset not found: {excel_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)

    try:
        raw_titles = _read_sheet_dicts(wb["Titles"])
        raw_wtw = _read_sheet_dicts(wb["Where to watch"])
        raw_dict = _read_sheet_dicts(wb["Data dictionary"])
        raw_credits = _read_sheet_dicts(wb["Sources and credits"])
    finally:
        wb.close()

    titles_clean = clean_titles(raw_titles)
    wtw_clean = clean_where_to_watch(raw_wtw)
    dict_clean = [
        {k: _clean_str(v) for k, v in row.items()} for row in raw_dict
    ]
    credits_clean = [
        {k: _clean_str(v) for k, v in row.items()} for row in raw_credits
    ]
    availability_index = build_availability_index(titles_clean, wtw_clean)

    outputs = {
        "titles_clean.json": titles_clean,
        "where_to_watch_clean.json": wtw_clean,
        "data_dictionary.json": dict_clean,
        "sources_and_credits.json": credits_clean,
        "availability_by_title.json": availability_index,
    }

    for filename, payload in outputs.items():
        (output_dir / filename).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "Titles": len(titles_clean),
        "Where to watch": len(wtw_clean),
        "Data dictionary": len(dict_clean),
        "Sources and credits": len(credits_clean),
        "Availability index keys": len(availability_index),
    }


if __name__ == "__main__":
    counts = run_cleaning()
    print("Cleaning complete. Row counts:", counts)

