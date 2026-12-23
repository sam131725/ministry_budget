"""Chroma vector store, and hybrid (meaning + keyword) search."""
import chromadb
from chromadb.config import Settings

from . import db
from .config import ROOT

CHROMA_DIR = ROOT / "data" / "chroma"
COLLECTION = "budget_passages"


def _client():
    return chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))


def build_index():
    """Embed every passage with Chroma's default local model (all-MiniLM-L6-v2, no API key)."""
    passages = db.all_passages()
    client = _client()
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    if passages:
        collection.add(ids=[str(p["id"]) for p in passages],
                       documents=[p["text"] for p in passages],
                       metadatas=[{"source": p["source"], "page": p["page"]} for p in passages])
    return len(passages)


def vector_search(query, limit=10):
    result = _client().get_collection(COLLECTION).query(query_texts=[query], n_results=limit)
    return [{"source": m["source"], "page": m["page"], "text": d}
            for d, m in zip(result["documents"][0], result["metadatas"][0])]


def hybrid_search(query, limit=6):
    """Reciprocal rank fusion: passages ranked well by either method rise to the top."""
    scores, found = {}, {}
    for ranking in (vector_search(query), db.search_documents(query, 10)):
        for rank, passage in enumerate(ranking):
            key = (passage["source"], passage["text"])
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)
            found[key] = passage
    return [found[k] for k in sorted(scores, key=scores.get, reverse=True)[:limit]]
