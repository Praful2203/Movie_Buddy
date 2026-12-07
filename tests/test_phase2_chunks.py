"""Phase 2 chunking verification tests."""

import json
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT_DIR / "Data" / "processed" / "chunks.json"


class TestPhase2Chunks(unittest.TestCase):
    """Verify 3,000 cohesive chunks and ChromaDB-compatible metadata."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))

    def test_exact_chunk_count_and_unique_ids(self) -> None:
        self.assertEqual(len(self.chunks), 3000)
        ids = {c["id"] for c in self.chunks}
        self.assertEqual(len(ids), 3000)

    def test_non_empty_text_and_length_bounds(self) -> None:
        for chunk in self.chunks:
            text = chunk["text"]
            self.assertTrue(text.strip())
            # Well within BAAI/bge-small-en-v1.5 512-token window
            self.assertLess(len(text.split()), 300)

    def test_metadata_scalar_types_only(self) -> None:
        required_keys = {"title_id", "type", "title", "language", "certification_in", "free_to_watch", "tmdb_url"}
        for chunk in self.chunks:
            meta = chunk["metadata"]
            self.assertTrue(required_keys.issubset(meta.keys()))
            for k, v in meta.items():
                self.assertIsNotNone(v, f"Metadata key {k} must not be None")
                self.assertIsInstance(v, (str, int, float, bool))


if __name__ == "__main__":
    unittest.main()
