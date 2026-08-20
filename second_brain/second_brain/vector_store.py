"""ChromaDB vector store for semantic search."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings


class VectorStore:
    COLLECTION = "notes"

    def __init__(self, chroma_path: Path, embedding_model: str = "all-MiniLM-L6-v2"):
        self.chroma_path = chroma_path
        self.embedding_model_name = embedding_model
        self._client: chromadb.ClientAPI | None = None
        self._collection = None
        self._embedder = None

    def _get_embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer(self.embedding_model_name)
        return self._embedder

    def _embed(self, texts: list[str]) -> list[list[float]]:
        model = self._get_embedder()
        embeddings = model.encode(texts, show_progress_bar=False)
        return embeddings.tolist()

    @property
    def client(self) -> chromadb.ClientAPI:
        if self._client is None:
            self.chroma_path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self.chroma_path),
                settings=Settings(anonymized_telemetry=False),
            )
        return self._client

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self.COLLECTION,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert_note(
        self,
        note_id: str,
        title: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        text = f"{title}\n\n{content}"
        embedding = self._embed([text])[0]
        meta = {"title": title, **(metadata or {})}
        self.collection.upsert(
            ids=[note_id],
            embeddings=[embedding],
            documents=[text[:8000]],
            metadatas=[meta],
        )

    def delete_note(self, note_id: str) -> None:
        try:
            self.collection.delete(ids=[note_id])
        except Exception:
            pass

    def reset_handles(self) -> None:
        """Drop cached Chroma client/collection so the next access reopens disk state."""
        self._collection = None
        self._client = None

    def wipe(self) -> None:
        try:
            self.client.delete_collection(self.COLLECTION)
        except Exception:
            pass
        self.reset_handles()

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        if self.collection.count() == 0:
            return []

        embedding = self._embed([query])[0]
        results = self.collection.query(
            query_embeddings=[embedding],
            n_results=min(limit, self.collection.count()),
            include=["documents", "metadatas", "distances"],
        )

        items: list[dict[str, Any]] = []
        if not results["ids"] or not results["ids"][0]:
            return items

        for i, note_id in enumerate(results["ids"][0]):
            distance = results["distances"][0][i] if results["distances"] else 0
            similarity = 1 - distance
            items.append(
                {
                    "id": note_id,
                    "title": (results["metadatas"][0][i] or {}).get("title", note_id),
                    "snippet": (results["documents"][0][i] or "")[:500],
                    "similarity": round(similarity, 4),
                }
            )
        return items

    def find_unlinked_similar(
        self,
        note_id: str,
        linked_ids: set[str],
        limit: int = 5,
        threshold: float = 0.5,
    ) -> list[dict[str, Any]]:
        note = self.collection.get(ids=[note_id], include=["documents"])
        if not note["documents"]:
            return []

        query_text = note["documents"][0]
        results = self.search(query_text, limit=limit + len(linked_ids) + 1)
        return [
            r
            for r in results
            if r["id"] != note_id
            and r["id"] not in linked_ids
            and r["similarity"] >= threshold
        ][:limit]
