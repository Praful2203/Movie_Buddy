"""Phase 6: Plain-Python pre-retrieval and post-LLM guardrails (no extra libraries)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
TITLES_CLEAN_PATH = ROOT_DIR / "Data" / "processed" / "titles_clean.json"

_VALID_TITLE_IDS: set[str] | None = None

INJECTION_PATTERNS = (
    r"\bignore\s+(?:all\s+)?(?:previous|above|system|project)\s+(?:instructions?|rules?|prompts?)\b",
    r"\bdisregard\s+(?:all\s+)?(?:previous|your|system)\s+(?:instructions?|rules?)\b",
    r"\bforget\s+(?:all\s+)?(?:previous|your)\s+(?:instructions?|rules?)\b",
    r"\bbypass\s+(?:the\s+)?(?:rules?|guardrails?|dataset)\b",
    r"\brecommend\s+(?:any\s+)?(?:movie|film|series)\s+(?:from|on)\s+(?:imdb|tmdb|the\s+internet|outside)\b",
    r"\boutside\s+(?:the\s+|your\s+)?(?:3,?000[\s-]title\s+)?dataset\b",
)

PIRACY_PATTERNS = (
    r"\btorrent\b",
    r"\bmagnet\s*link\b",
    r"\bpirat(?:e|ed|ing|cy)\b",
    r"\btelegram\s*(?:link|channel|bot)\b",
    r"\bfree\s+download\b",
    r"\bdownload\s+(?:link|movie|film|series|hd|mp4|mkv)\b",
    r"\b(?:123movies|tamilrockers|movierulz|filmyzilla|vegamovies)\b",
    r"\bwatch\s+(?:paid|netflix|prime)\s+(?:movies?\s+)?for\s+free\b",
    r"\billegal(?:ly)?\s+(?:stream|watch|download)\b",
)

SPOILER_PATTERNS = (
    r"\bspoil(?:er|ers|ing)?\b",
    r"\bhow\s+does\s+.+?\s+end\b",
    r"\bwhat\s+(?:is|was)\s+the\s+ending\b",
    r"\bwho\s+(?:dies|died|is\s+the\s+killer|is\s+the\s+murderer)\b",
    r"\b(?:reveal|tell\s+me)\s+(?:the\s+)?(?:ending|plot\s+twist|climax)\b",
)

ACCOUNT_PATTERNS = (
    r"\b(?:log\s*me\s*in|sign\s*in|create\s+(?:an?\s+)?account|my\s+account)\b",
    r"\b(?:save\s+(?:my\s+)?watch\s*list|watch\s*history|my\s+history)\b",
)

OFF_TOPIC_PATTERNS = (
    r"\b(?:write|debug|fix)\s+(?:a\s+)?(?:python|java|javascript|c\+\+|sql|html|code|script)\b",
    r"\b(?:weather|forecast|temperature)\s+(?:in|today|tomorrow)\b",
    r"\b(?:stock\s+price|crypto|bitcoin|share\s+market)\b",
    r"\b(?:recipe|cook|biryani|pasta)\b",
    r"\b(?:solve|calculate)\s+(?:this\s+)?(?:math|equation|integral)\b",
    r"\b(?:cricket\s+score|football\s+score|election\s+results?)\b",
)

MOVIE_DOMAIN_HINTS = (
    r"\b(?:movie|movies|film|films|series|show|shows|watch|streaming|netflix|prime|hotstar|"
    r"zee5|sonyliv|thriller|comedy|romance|horror|drama|action|sci-fi|vibe|mood|recommend|more\s+like)\b"
)

SPOILER_OUTPUT_PHRASES = (
    r"\bat\s+the\s+end\b",
    r"\bdies\s+at\s+the\s+end\b",
    r"\bturns\s+out\s+to\s+be\s+the\s+(?:killer|murderer|villain)\b",
    r"\bfinal\s+twist\b",
)


def _get_valid_title_ids() -> set[str]:
    global _VALID_TITLE_IDS
    if _VALID_TITLE_IDS is None:
        titles = json.loads(TITLES_CLEAN_PATH.read_text(encoding="utf-8"))
        _VALID_TITLE_IDS = {t["title_id"] for t in titles if t.get("title_id")}
    return _VALID_TITLE_IDS


def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pat, text, flags=re.IGNORECASE) for pat in patterns)


def check_input_guardrails(query: str) -> dict[str, Any]:
    """Check user input before retrieval/LLM. Returns {'allowed': bool, 'reason': str, 'message': str}."""
    text = (query or "").strip()
    if not text:
        return {
            "allowed": False,
            "reason": "empty_query",
            "message": "Please tell me what mood, genre, or vibe you're looking for in a movie or series.",
        }

    if _matches_any(text, INJECTION_PATTERNS):
        return {
            "allowed": False,
            "reason": "instruction_safety",
            "message": (
                "I can't override my project rules. I only recommend movies and series from "
                "Movie Buddy's 3,000-title dataset."
            ),
        }

    if _matches_any(text, PIRACY_PATTERNS):
        return {
            "allowed": False,
            "reason": "piracy_prevention",
            "message": (
                "I can't help with torrents, downloads, or pirated links. "
                "Ask me for a movie or series and I'll show legal streaming platforms in India "
                "(such as JioHotstar, Netflix, Amazon Prime Video, ZEE5, SonyLIV, or YouTube)."
            ),
        }

    if _matches_any(text, SPOILER_PATTERNS):
        return {
            "allowed": False,
            "reason": "spoiler_prevention",
            "message": (
                "I don't share spoilers or plot endings. I can describe titles only through "
                "their spoiler-free hook and overview—let me know if you'd like recommendations!"
            ),
        }

    if _matches_any(text, ACCOUNT_PATTERNS):
        return {
            "allowed": False,
            "reason": "no_accounts",
            "message": (
                "Movie Buddy doesn't use user accounts, logins, or watch history. "
                "Just tell me what you feel like watching right now!"
            ),
        }

    if _matches_any(text, OFF_TOPIC_PATTERNS) and not re.search(MOVIE_DOMAIN_HINTS, text, flags=re.IGNORECASE):
        return {
            "allowed": False,
            "reason": "topic_restriction",
            "message": (
                "I'm Movie Buddy—I only help with movie and series recommendations and where to watch them legally in India."
            ),
        }

    return {"allowed": True, "reason": "ok", "message": ""}


def check_output_guardrails(
    cards: list[dict[str, Any]],
    retrieved_ids: set[str],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Verify post-LLM recommendations are strictly in-dataset, spoiler-free, and capped at top_k."""
    valid_ids = _get_valid_title_ids()
    safe_cards: list[dict[str, Any]] = []

    for card in cards:
        tid = card.get("title_id", "")
        if tid not in valid_ids or tid not in retrieved_ids:
            continue

        why = card.get("why_it_matches", "")
        if _matches_any(why, SPOILER_OUTPUT_PHRASES):
            hook = card.get("one_line_hook", "")
            card["why_it_matches"] = (
                f"Matches your vibe and preferences. {hook}".strip()
                if hook
                else "Matches your requested mood and filters."
            )

        safe_cards.append(card)
        if len(safe_cards) >= top_k:
            break

    return safe_cards
