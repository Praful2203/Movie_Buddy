"""Phase 4 retrieval verification tests (no LLM)."""

import unittest

from src.retrieve import retrieve


class TestPhase4Retrieval(unittest.TestCase):
    """Verify fact/free/runtime filters, 'more like', and 0-match handling."""

    def test_multi_filter_free_runtime_language(self) -> None:
        out = retrieve("Something light about friendship, Kannada or Hindi, under 2 hours, free to watch")
        self.assertGreater(out["matched"], 0)
        self.assertLessEqual(out["matched"], 5)
        for item in out["results"]:
            meta = item["metadata"]
            self.assertIn(meta["language"], {"Kannada", "Hindi"})
            self.assertLessEqual(meta["runtime_min"], 120)
            self.assertTrue(meta["free_to_watch"])
            self.assertTrue(
                any(r["access_type"] in {"Free", "Free with ads"} for r in item["where_to_watch"])
            )

    def test_more_like_in_dataset(self) -> None:
        out = retrieve("More like Iron Man")
        self.assertEqual(out["matched"], 5)
        ids = {r["title_id"] for r in out["results"]}
        self.assertNotIn("m_1726", ids)

    def test_more_like_out_of_dataset(self) -> None:
        out = retrieve("More like Totally Nonexistent Movie 99999")
        self.assertEqual(out["matched"], 0)
        self.assertIn("not found in the 3,000-title dataset", out["message"])

    def test_zero_match_triggers_relaxation(self) -> None:
        out = retrieve("1950s Kannada comedy movie free to watch")
        self.assertEqual(out["matched"], 0)
        self.assertIn("No matching titles were found", out["message"])
        self.assertIn("era/year", out["relax_suggestions"])


if __name__ == "__main__":
    unittest.main()
