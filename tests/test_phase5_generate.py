"""Phase 5 Groq generation verification tests."""

import unittest

from src.generate import GROQ_MODEL, MAX_TOKENS, TEMPERATURE, generate_recommendations

REQUIRED_CARD_KEYS = {
    "title_id",
    "title",
    "type",
    "year",
    "language",
    "runtime_or_seasons",
    "rating",
    "one_line_hook",
    "why_it_matches",
    "where_to_watch_in",
    "streaming_platforms",
    "availability_checked_as_of",
    "tmdb_url",
}


class TestPhase5Generate(unittest.TestCase):
    """Verify Groq openai/gpt-oss-20b grounded generation and 0-match handling."""

    def test_model_config(self) -> None:
        self.assertEqual(GROQ_MODEL, "openai/gpt-oss-20b")
        self.assertEqual(TEMPERATURE, 0.2)
        self.assertEqual(MAX_TOKENS, 500)

    def test_live_grounded_recommendations(self) -> None:
        out = generate_recommendations(
            "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
        )
        self.assertGreater(out["matched"], 0)
        self.assertLessEqual(out["matched"], 5)
        for card in out["recommendations"]:
            self.assertTrue(REQUIRED_CARD_KEYS.issubset(card.keys()))
            self.assertTrue(card["why_it_matches"])
            self.assertTrue(card["tmdb_url"].startswith("https://www.themoviedb.org/"))

    def test_zero_match_no_hallucination(self) -> None:
        out = generate_recommendations("1950s Kannada comedy movie free to watch")
        self.assertEqual(out["matched"], 0)
        self.assertEqual(out["recommendations"], [])
        self.assertIn("No matching titles were found", out["message"])


if __name__ == "__main__":
    unittest.main()
