"""Phase 2: Build 1 cohesive enriched chunk per title for embedding and retrieval."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "Data" / "processed"
TITLES_CLEAN_PATH = PROCESSED_DIR / "titles_clean.json"
CHUNKS_PATH = PROCESSED_DIR / "chunks.json"

METADATA_FIELDS = (
    "title_id",
    "type",
    "title",
    "original_title",
    "language",
    "industry",
    "origin_country",
    "release_year",
    "era",
    "runtime_min",
    "length_bucket",
    "seasons",
    "episodes",
    "binge_hours",
    "status",
    "certification_in",
    "genres",
    "mood",
    "themes",
    "intensity",
    "watch_with",
    "content_notes",
    "streaming_in",
    "free_to_watch",
    "rating",
    "vote_count",
    "popularity",
    "hook",
    "overview",
    "director_or_creator",
    "top_cast",
    "poster_url",
    "watch_page_url",
    "tmdb_url",
    "imdb_url",
    "data_as_of",
)


def build_chunk_text(row: dict[str, Any]) -> str:
    """Combine search_text with mood, themes, creator, and cast for richer vibe recall."""
    base = (row.get("search_text") or "").strip()
    extras: list[str] = []
    if row.get("mood"):
        extras.append(f"Mood: {row['mood']}.")
    if row.get("themes"):
        extras.append(f"Themes: {row['themes']}.")
    if row.get("director_or_creator"):
        extras.append(f"Director/Creator: {row['director_or_creator']}.")
    if row.get("top_cast"):
        extras.append(f"Cast: {row['top_cast']}.")

    if not extras:
        return base
    return f"{base} {' '.join(extras)}".strip()


def build_chunk_metadata(row: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Extract ChromaDB-compatible scalar metadata (omitting None values)."""
    meta: dict[str, str | int | float | bool] = {}
    for field in METADATA_FIELDS:
        val = row.get(field)
        if val is None:
            continue
        if isinstance(val, (str, int, float, bool)):
            meta[field] = val
        else:
            meta[field] = str(val)
    return meta


def create_chunks(
    titles_path: Path = TITLES_CLEAN_PATH,
    output_path: Path = CHUNKS_PATH,
) -> list[dict[str, Any]]:
    """Generate 1 enriched chunk per title and persist to Data/processed/chunks.json."""
    titles = json.loads(titles_path.read_text(encoding="utf-8"))
    chunks: list[dict[str, Any]] = []

    for row in titles:
        text = build_chunk_text(row)
        metadata = build_chunk_metadata(row)
        chunks.append(
            {
                "id": row["title_id"],
                "text": text,
                "metadata": metadata,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return chunks


if __name__ == "__main__":
    generated = create_chunks()
    print(f"Generated {len(generated)} chunks -> {CHUNKS_PATH}")
