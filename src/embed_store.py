"""Phase 3: Embed all 3,000 chunks with FastEmbed (BAAI/bge-small-en-v1.5) and store in ChromaDB."""

from __future__ import annotations

import os

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import json
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv
from fastembed import TextEmbedding
from huggingface_hub import snapshot_download

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=ROOT_DIR / ".env")

CHUNKS_PATH = ROOT_DIR / "Data" / "processed" / "chunks.json"
CHROMA_DIR = ROOT_DIR / os.getenv("CHROMA_DIR", "Data/chroma")
MODEL_LOCAL_DIR = ROOT_DIR / ".model_cache" / "bge-small-en-v1.5"
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION", "movie_buddy_titles")
EMBED_MODEL_NAME = os.getenv("EMBED_MODEL_NAME", "BAAI/bge-small-en-v1.5")
HF_ONNX_REPO = "Qdrant/bge-small-en-v1.5-onnx-Q"


def get_embedder(model_dir: Path = MODEL_LOCAL_DIR) -> TextEmbedding:
    """Load FastEmbed BAAI/bge-small-en-v1.5 from a local directory (cross-platform, no symlinks)."""
    if not (model_dir / "model_optimized.onnx").is_file():
        model_dir.mkdir(parents=True, exist_ok=True)
        snapshot_download(repo_id=HF_ONNX_REPO, local_dir=str(model_dir))
    return TextEmbedding(model_name=EMBED_MODEL_NAME, specific_model_path=str(model_dir))


def build_vector_store(
    chunks_path: Path = CHUNKS_PATH,
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
    batch_size: int = 128,
) -> int:
    """Embed all chunks on CPU via FastEmbed ONNX and upsert into local persistent ChromaDB."""
    chunks: list[dict[str, Any]] = json.loads(chunks_path.read_text(encoding="utf-8"))
    chroma_dir.mkdir(parents=True, exist_ok=True)

    embedder = get_embedder()
    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        ids = [item["id"] for item in batch]
        docs = [item["text"] for item in batch]
        metas = [item["metadata"] for item in batch]
        vectors = [vec.tolist() for vec in embedder.embed(docs)]

        collection.upsert(
            ids=ids,
            documents=docs,
            metadatas=metas,
            embeddings=vectors,
        )
        print(f"Upserted {min(start + batch_size, total)}/{total} chunks...")

    return collection.count()


def smoke_test_query(
    query: str = "light heartwarming movie about friendship",
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
) -> list[dict[str, Any]]:
    """Run a quick semantic + metadata smoke test against Data/chroma."""
    embedder = get_embedder()
    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_collection(name=collection_name)

    q_vec = next(embedder.embed([query])).tolist()
    res = collection.query(
        query_embeddings=[q_vec],
        n_results=3,
        where={"intensity": "Light"},
    )
    hits: list[dict[str, Any]] = []
    for tid, meta, dist in zip(res["ids"][0], res["metadatas"][0], res["distances"][0]):
        hits.append(
            {
                "title_id": tid,
                "title": meta.get("title"),
                "language": meta.get("language"),
                "intensity": meta.get("intensity"),
                "distance": round(float(dist), 4),
            }
        )
    return hits


if __name__ == "__main__":
    count = build_vector_store()
    print(f"ChromaDB collection '{COLLECTION_NAME}' persisted at {CHROMA_DIR} with {count} records.")
    sample_hits = smoke_test_query()
    print("Smoke test top 3 (intensity=Light):", sample_hits)
