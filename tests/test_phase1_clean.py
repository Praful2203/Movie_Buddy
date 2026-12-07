"""Phase 1 data loading and cleaning verification tests."""

import json
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "Data" / "processed"


class TestPhase1Clean(unittest.TestCase):
    """Verify cleaned datasets match Data Dictionary rules and counts."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.titles = json.loads((PROCESSED_DIR / "titles_clean.json").read_text(encoding="utf-8"))
        cls.wtw = json.loads((PROCESSED_DIR / "where_to_watch_clean.json").read_text(encoding="utf-8"))
        cls.data_dict = json.loads((PROCESSED_DIR / "data_dictionary.json").read_text(encoding="utf-8"))
        cls.credits = json.loads((PROCESSED_DIR / "sources_and_credits.json").read_text(encoding="utf-8"))
        cls.avail = json.loads((PROCESSED_DIR / "availability_by_title.json").read_text(encoding="utf-8"))

    def test_expected_row_counts(self) -> None:
        self.assertEqual(len(self.titles), 3000)
        self.assertEqual(len(self.wtw), 8886)
        self.assertGreater(len(self.data_dict), 40)
        self.assertGreaterEqual(len(self.credits), 5)
        self.assertEqual(len(self.avail), 3000)

    def test_no_empty_certification_and_normalized_ua(self) -> None:
        certs = {t["certification_in"] for t in self.titles}
        self.assertNotIn("", certs)
        self.assertNotIn("UA ", certs)
        self.assertNotIn("U/A", certs)
        self.assertIn("Unknown", certs)

    def test_booleans_and_platform_group(self) -> None:
        for t in self.titles:
            self.assertIsInstance(t["free_to_watch"], bool)
            self.assertIsInstance(t["has_plot"], bool)
            self.assertIsInstance(t["genres_list"], list)
        for w in self.wtw:
            self.assertTrue(w["platform_group"], "platform_group must be non-empty")
            self.assertEqual(w["region"], "IN")


if __name__ == "__main__":
    unittest.main()

