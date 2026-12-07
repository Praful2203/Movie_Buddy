"""Phase 3 embeddings and ChromaDB verification tests."""

import unittest
from pathlib import Path

import chromadb

from src.embed_store import CHROMA_DIR, COLLECTION_NAME, get_embedder


class TestPhase3Embeddings(unittest.TestCase):
    """Verify persistent ChromaDB in Data/chroma contains 3,000 embedded chunks."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        cls.collection = cls.client.get_collection(name=COLLECTION_NAME)
        cls.embedder = get_embedder()

    def test_chroma_directory_and_record_count(self) -> None:
        self.assertTrue(Path(CHROMA_DIR).is_dir())
        self.assertEqual(self.collection.count(), 3000)

    def test_embedding_dimension_is_384(self) -> None:
        vec = next(self.embedder.embed(["feel good friendship movie"]))
        self.assertEqual(len(vec), 384)

    def test_semantic_and_metadata_query(self) -> None:
        q_vec = next(self.embedder.embed(["space survival friendship science"])).tolist()
        res = self.collection.query(
            query_embeddings=[q_vec],
            n_results=5,
            where={"type": "Movie"},
        )
        ids = res["ids"][0]
        metas = res["metadatas"][0]
        self.assertEqual(len(ids), 5)
        for meta in metas:
            self.assertEqual(meta["type"], "Movie")
            self.assertIn("title", meta)
            self.assertIn("tmdb_url", meta)


if __name__ == "__main__":
    unittest.main()
