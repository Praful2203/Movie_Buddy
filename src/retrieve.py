"""Phase 4: Two-stage hybrid retrieval (no LLM) over Data/chroma and availability_by_title.json."""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv

from src.embed_store import CHROMA_DIR, COLLECTION_NAME, get_embedder

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=ROOT_DIR / ".env")
DEFAULT_TOP_K = int(os.getenv("TOP_K", "5"))
CANDIDATE_POOL_SIZE = int(os.getenv("CANDIDATE_POOL_SIZE", "300"))
PROCESSED_DIR = ROOT_DIR / "Data" / "processed"
TITLES_CLEAN_PATH = PROCESSED_DIR / "titles_clean.json"
AVAILABILITY_PATH = PROCESSED_DIR / "availability_by_title.json"

LANGUAGE_ALIASES = {
    "kannada": "Kannada",
    "sandalwood": "Kannada",
    "hindi": "Hindi",
    "bollywood": "Hindi",
    "tamil": "Tamil",
    "kollywood": "Tamil",
    "telugu": "Telugu",
    "tollywood": "Telugu",
    "malayalam": "Malayalam",
    "mollywood": "Malayalam",
    "english": "English",
    "hollywood": "English",
    "korean": "Korean",
    "k-drama": "Korean",
    "kdrama": "Korean",
    "japanese": "Japanese",
    "anime": "Japanese",
    "spanish": "Spanish",
    "french": "French",
}

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "amazon prime video": "Amazon Prime Video",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "jio hotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "disney+ hotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "sun nxt": "Sun NXT",
    "sunnxt": "Sun NXT",
    "youtube": "YouTube",
    "aha": "aha",
    "mx player": "MX Player",
    "manoramamax": "ManoramaMAX",
    "lionsgate play": "Lionsgate Play",
    "crunchyroll": "Crunchyroll",
    "mubi": "MUBI",
    "vi movies and tv": "Vi Movies and TV",
    "apple tv": "Apple TV",
    "hungama play": "Hungama Play",
    "shemaroome": "ShemarooMe",
    "google play movies": "Google Play Movies",
}

GENRE_ALIASES = {
    "comedy": "Comedy",
    "thriller": "Thriller",
    "horror": "Horror",
    "romance": "Romance",
    "romantic": "Romance",
    "action": "Action",
    "drama": "Drama",
    "sci-fi": "Science Fiction",
    "science fiction": "Science Fiction",
    "scifi": "Science Fiction",
    "animation": "Animation",
    "animated": "Animation",
    "mystery": "Mystery",
    "crime": "Crime",
    "adventure": "Adventure",
    "documentary": "Documentary",
    "fantasy": "Fantasy",
    "family": "Family",
    "musical": "Music",
    "war": "War",
    "western": "Western",
    "history": "History",
}

AVOID_PATTERNS = {
    r"\b(?:no|avoid|without)\s+violence\b": "Violence",
    r"\b(?:no|avoid|without)\s+gore\b": "Gore",
    r"\b(?:no|avoid|without)\s+drugs?\b": "Drugs",
    r"\b(?:no|avoid|without)\s+(?:sexual\s+content|nudity|sex)\b": "Sexual content",
    r"\b(?:no|avoid|without)\s+(?:suicide|self[\s-]harm)\b": "Suicide or self harm",
    r"\b(?:no|avoid|without)\s+(?:strong\s+language|profanity|swearing)\b": "Strong language",
    r"\b(?:no|avoid|without)\s+(?:adults?\s+only|a[\s-]rated)\b": "Adults only (A)",
}

_EMBEDDER = None
_COLLECTION = None
_AVAILABILITY: dict[str, list[dict[str, str]]] | None = None
_TITLE_LOOKUP: dict[str, str] | None = None
_RESOURCE_LOCK = threading.Lock()


def _get_resources():
    global _EMBEDDER, _COLLECTION, _AVAILABILITY, _TITLE_LOOKUP
    with _RESOURCE_LOCK:
        if _EMBEDDER is None:
            _EMBEDDER = get_embedder()
        if _COLLECTION is None:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            _COLLECTION = client.get_collection(name=COLLECTION_NAME)
        if _AVAILABILITY is None:
            _AVAILABILITY = json.loads(AVAILABILITY_PATH.read_text(encoding="utf-8"))
        if _TITLE_LOOKUP is None:
            titles = json.loads(TITLES_CLEAN_PATH.read_text(encoding="utf-8"))
            lookup: dict[str, str] = {}
            for t in titles:
                if t.get("title"):
                    lookup[t["title"].strip().lower()] = t["title_id"]
                if t.get("original_title"):
                    lookup.setdefault(t["original_title"].strip().lower(), t["title_id"])
            _TITLE_LOOKUP = lookup
    return _EMBEDDER, _COLLECTION, _AVAILABILITY, _TITLE_LOOKUP


@dataclass
class ParsedQuery:
    raw_query: str
    vibe_text: str
    more_like_title: str | None = None
    media_type: str | None = None
    languages: list[str] = field(default_factory=list)
    era: str | None = None
    year_eq: int | None = None
    year_min: int | None = None
    year_max: int | None = None
    max_runtime_min: int | None = None
    min_runtime_min: int | None = None
    free_only: bool = False
    platforms: list[str] = field(default_factory=list)
    certification: str | None = None
    intensity: str | None = None
    avoid_notes: list[str] = field(default_factory=list)
    watch_with: str | None = None
    genres: list[str] = field(default_factory=list)

    def active_filter_names(self) -> list[str]:
        names: list[str] = []
        if self.media_type:
            names.append("type")
        if self.languages:
            names.append("language")
        if self.era or self.year_eq or self.year_min or self.year_max:
            names.append("era/year")
        if self.max_runtime_min or self.min_runtime_min:
            names.append("runtime")
        if self.free_only:
            names.append("free_to_watch")
        if self.platforms:
            names.append("platform")
        if self.certification:
            names.append("certification")
        if self.intensity:
            names.append("intensity")
        if self.avoid_notes:
            names.append("content_to_avoid")
        if self.watch_with:
            names.append("watch_with")
        if self.genres:
            names.append("genres")
        return names

    def has_post_filters(self) -> bool:
        return bool(self.platforms or self.avoid_notes or self.watch_with or self.genres or self.free_only)


def parse_query(query: str) -> ParsedQuery:
    """Deterministically extract all 10 filters, genres, and 'more like [title]' without an LLM."""
    text = (query or "").strip()
    low = text.lower()
    parsed = ParsedQuery(raw_query=text, vibe_text=text)

    # 1. "more like [title]"
    ml_match = re.search(
        r"(?:more\s+like|similar\s+to)\s+[\"']?([^\"'\n.;!?]+?)[\"']?(?:\s+(?:but|in|on|under|with|from|for)\b|$)",
        low,
    )
    if ml_match:
        parsed.more_like_title = ml_match.group(1).strip(" ,.")

    # 2. Type (Movie vs Series)
    has_movie = bool(re.search(r"\b(movies?|films?)\b", low))
    has_series = bool(re.search(r"\b(series|shows?|tv\s*shows?|web\s*series|kdramas?|k-dramas?)\b", low))
    if has_movie and not has_series:
        parsed.media_type = "Movie"
    elif has_series and not has_movie:
        parsed.media_type = "Series"

    # 3. Languages
    langs: list[str] = []
    for alias, canonical in LANGUAGE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", low) and canonical not in langs:
            langs.append(canonical)
    parsed.languages = langs

    # 4. Era / Year
    decade_match = re.search(r"\b(19\d0|20[0-2]0)s\b", low)
    short_decade = re.search(r"\b([789]0)s\b", low)
    if decade_match:
        parsed.era = f"{decade_match.group(1)}s"
    elif short_decade:
        parsed.era = f"19{short_decade.group(1)}s"
    else:
        before_m = re.search(r"\b(?:before|pre)\s+(19\d{2}|20[0-2]\d)\b", low)
        after_m = re.search(r"\b(?:after|since|from)\s+(19\d{2}|20[0-2]\d)\b", low)
        exact_m = re.search(r"\b(?:in|released\s+in)\s+(19\d{2}|20[0-2]\d)\b", low)
        if before_m:
            parsed.year_max = int(before_m.group(1)) - 1
        elif after_m:
            parsed.year_min = int(after_m.group(1))
        elif exact_m:
            parsed.year_eq = int(exact_m.group(1))

    # 5. Runtime
    under_hr = re.search(r"\b(?:under|less\s+than|below|max)\s+(\d+(?:\.\d+)?)\s*(?:hrs?|hours?)\b", low)
    under_min = re.search(r"\b(?:under|less\s+than|below|max)\s+(\d+)\s*(?:mins?|minutes?)\b", low)
    over_hr = re.search(r"\b(?:over|more\s+than|above|at\s+least)\s+(\d+(?:\.\d+)?)\s*(?:hrs?|hours?)\b", low)
    over_min = re.search(r"\b(?:over|more\s+than|above|at\s+least)\s+(\d+)\s*(?:mins?|minutes?)\b", low)
    if under_hr:
        parsed.max_runtime_min = int(float(under_hr.group(1)) * 60)
    elif under_min:
        parsed.max_runtime_min = int(under_min.group(1))
    if over_hr:
        parsed.min_runtime_min = int(float(over_hr.group(1)) * 60)
    elif over_min:
        parsed.min_runtime_min = int(over_min.group(1))

    # 6. Free to watch
    if re.search(r"\b(?:free\s+to\s+watch|free\s+with\s+ads|watch\s+for\s+free|free)\b", low):
        parsed.free_only = True

    # 7. Platforms (canonical platform_group)
    platforms: list[str] = []
    for alias in sorted(PLATFORM_ALIASES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", low):
            canonical = PLATFORM_ALIASES[alias]
            if canonical not in platforms:
                platforms.append(canonical)
    parsed.platforms = platforms

    # 8. Certificate (keep Unknown distinct)
    if re.search(r"\bu/a\s*16\+\b", low):
        parsed.certification = "U/A 16+"
    elif re.search(r"\bu/a\s*13\+\b", low):
        parsed.certification = "U/A 13+"
    elif re.search(r"\bu/a\s*7\+\b", low):
        parsed.certification = "U/A 7+"
    elif re.search(r"\b(?:ua|u/a)\b", low):
        parsed.certification = "UA"
    elif re.search(r"\bu[\s-]rated\b|\bcertificate\s+u\b|\bonly\s+u\b", low):
        parsed.certification = "U"
    elif re.search(r"\ba[\s-]rated\b|\bcertificate\s+a\b", low) and not re.search(r"\bno\s+a[\s-]rated\b", low):
        parsed.certification = "A"

    # 9. Intensity
    if re.search(r"\blight\b", low):
        parsed.intensity = "Light"
    elif re.search(r"\bmedium\b", low):
        parsed.intensity = "Medium"
    elif re.search(r"\bheavy\b|\bintense\b|\bdark\b", low):
        parsed.intensity = "Heavy"

    # 10. Content to avoid
    avoid: list[str] = []
    for pat, label in AVOID_PATTERNS.items():
        if re.search(pat, low) and label not in avoid:
            avoid.append(label)
    parsed.avoid_notes = avoid

    # 11. Watch with
    if re.search(r"\b(?:with\s+family|family[\s-]friendly|family\s+thriller|family\s+comedy|family\s+movie|family)\b", low):
        parsed.watch_with = "Family"
    elif re.search(r"\b(?:with\s+friends|friends)\b", low):
        parsed.watch_with = "Friends"
    elif re.search(r"\b(?:date\s+night|with\s+(?:partner|girlfriend|boyfriend)|date)\b", low):
        parsed.watch_with = "Date"
    elif re.search(r"\b(?:alone|solo|by\s+myself)\b", low):
        parsed.watch_with = "Alone"

    # 12. Genres (avoid treating "family movie" as Family genre unless no other context, or match explicit genres)
    genres: list[str] = []
    for alias, canonical in GENRE_ALIASES.items():
        if alias == "family":
            continue
        if re.search(rf"\b{re.escape(alias)}\b", low) and canonical not in genres:
            genres.append(canonical)
    parsed.genres = genres

    return parsed


def build_chroma_where(parsed: ParsedQuery) -> dict[str, Any] | None:
    """Build ChromaDB 'where' filter for scalar facts, free_to_watch, and runtime."""
    clauses: list[dict[str, Any]] = []
    if parsed.media_type:
        clauses.append({"type": {"$eq": parsed.media_type}})
    if len(parsed.languages) == 1:
        clauses.append({"language": {"$eq": parsed.languages[0]}})
    elif len(parsed.languages) > 1:
        clauses.append({"language": {"$in": parsed.languages}})
    if parsed.era:
        clauses.append({"era": {"$eq": parsed.era}})
    if parsed.year_eq is not None:
        clauses.append({"release_year": {"$eq": parsed.year_eq}})
    if parsed.year_min is not None:
        clauses.append({"release_year": {"$gte": parsed.year_min}})
    if parsed.year_max is not None:
        clauses.append({"release_year": {"$lte": parsed.year_max}})
    if parsed.max_runtime_min is not None:
        clauses.append({"runtime_min": {"$lte": parsed.max_runtime_min}})
    if parsed.min_runtime_min is not None:
        clauses.append({"runtime_min": {"$gte": parsed.min_runtime_min}})
    if parsed.free_only:
        clauses.append({"free_to_watch": {"$eq": True}})
    if parsed.certification:
        clauses.append({"certification_in": {"$eq": parsed.certification}})
    if parsed.intensity:
        clauses.append({"intensity": {"$eq": parsed.intensity}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(
    tid: str,
    meta: dict[str, Any],
    parsed: ParsedQuery,
    availability: dict[str, list[dict[str, str]]],
) -> bool:
    if parsed.watch_with:
        ww = {x.strip() for x in str(meta.get("watch_with", "")).split(",") if x.strip()}
        if parsed.watch_with not in ww and "Anyone" not in ww:
            return False

    if parsed.avoid_notes:
        notes = {x.strip() for x in str(meta.get("content_notes", "")).split(",") if x.strip()}
        if any(bad in notes for bad in parsed.avoid_notes):
            return False

    if parsed.genres:
        gs = {x.strip().lower() for x in str(meta.get("genres", "")).split(",") if x.strip()}
        if not any(g.lower() in gs for g in parsed.genres):
            return False

    avail_rows = availability.get(tid, [])
    if parsed.free_only:
        has_free_row = any(r.get("access_type") in {"Free", "Free with ads"} for r in avail_rows)
        if not has_free_row:
            return False

    if parsed.platforms:
        wanted = set(parsed.platforms)
        if parsed.free_only:
            has_plat = any(
                r.get("platform_group") in wanted and r.get("access_type") in {"Free", "Free with ads"}
                for r in avail_rows
            )
        else:
            has_plat = any(r.get("platform_group") in wanted for r in avail_rows)
        if not has_plat:
            return False

    return True


def _run_search(
    q_vec: list[float],
    parsed: ParsedQuery,
    exclude_id: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    _, collection, availability, _ = _get_resources()
    where = build_chroma_where(parsed)
    pool_size = CANDIDATE_POOL_SIZE if parsed.has_post_filters() else 25

    res = collection.query(
        query_embeddings=[q_vec],
        n_results=pool_size,
        where=where,
    )
    if not res or not res.get("ids") or not res["ids"][0]:
        return []

    candidates: list[dict[str, Any]] = []
    for tid, meta, dist in zip(res["ids"][0], res["metadatas"][0], res["distances"][0]):
        if exclude_id and tid == exclude_id:
            continue
        if not _passes_post_filters(tid, meta, parsed, availability):
            continue
        similarity = round(max(0.0, 1.0 - float(dist)), 4)
        candidates.append(
            {
                "title_id": tid,
                "score": similarity,
                "distance": round(float(dist), 4),
                "metadata": meta,
                "where_to_watch": availability.get(tid, []),
            }
        )

    # Sort primarily by similarity score desc, tie-break by rating desc
    candidates.sort(
        key=lambda x: (x["score"], float(x["metadata"].get("rating") or 0.0)),
        reverse=True,
    )
    return candidates[:top_k]


def _suggest_relaxations(
    q_vec: list[float],
    parsed: ParsedQuery,
    exclude_id: str | None = None,
) -> list[str]:
    """Check which single-filter relaxations yield >0 matches."""
    suggestions: list[str] = []
    checks = [
        ("free_to_watch", {"free_only": False}),
        ("runtime", {"max_runtime_min": None, "min_runtime_min": None}),
        ("platform", {"platforms": []}),
        ("language", {"languages": []}),
        ("era/year", {"era": None, "year_eq": None, "year_min": None, "year_max": None}),
        ("certification", {"certification": None}),
        ("intensity", {"intensity": None}),
        ("watch_with", {"watch_with": None}),
        ("genres", {"genres": []}),
        ("type", {"media_type": None}),
    ]
    active = set(parsed.active_filter_names())
    for fname, overrides in checks:
        if fname not in active:
            continue
        relaxed = ParsedQuery(**{**parsed.__dict__, **overrides})
        if _run_search(q_vec, relaxed, exclude_id=exclude_id, top_k=1):
            suggestions.append(fname)
    if not suggestions and active:
        return sorted(active)
    return suggestions


def retrieve(query: str, top_k: int = 5) -> dict[str, Any]:
    """Retrieve up to top_k matching titles from ChromaDB + availability_by_title.json (no LLM)."""
    if not query or not query.strip():
        return {
            "query": query,
            "matched": 0,
            "results": [],
            "message": "Please enter a mood, vibe, or movie/series preference.",
            "relax_suggestions": [],
        }

    embedder, collection, _, title_lookup = _get_resources()
    parsed = parse_query(query)
    exclude_id: str | None = None

    if parsed.more_like_title:
        seed_id = title_lookup.get(parsed.more_like_title.lower())
        if not seed_id:
            return {
                "query": query,
                "parsed_filters": parsed.active_filter_names(),
                "matched": 0,
                "results": [],
                "message": f"Title '{parsed.more_like_title}' was not found in the 3,000-title dataset.",
                "relax_suggestions": ["Try a different title from the dataset or describe the vibe you want."],
            }
        seed_rec = collection.get(ids=[seed_id], include=["embeddings"])
        q_vec = [float(x) for x in seed_rec["embeddings"][0]]
        exclude_id = seed_id
    else:
        q_vec = next(embedder.embed([parsed.vibe_text[:1000]])).tolist()

    results = _run_search(q_vec, parsed, exclude_id=exclude_id, top_k=top_k)

    if not results:
        relax = _suggest_relaxations(q_vec, parsed, exclude_id=exclude_id)
        if relax:
            msg = f"No matching titles were found in the dataset. Try relaxing: {', '.join(relax)}."
        else:
            msg = "No matching titles were found in the dataset. Try broadening your filters or vibe description."
        return {
            "query": query,
            "parsed_filters": parsed.active_filter_names(),
            "matched": 0,
            "results": [],
            "message": msg,
            "relax_suggestions": relax,
        }

    return {
        "query": query,
        "parsed_filters": parsed.active_filter_names(),
        "matched": len(results),
        "results": results,
        "message": f"Found {len(results)} matching title(s) in the dataset.",
        "relax_suggestions": [],
    }
