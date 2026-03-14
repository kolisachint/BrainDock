"""
ChromaVectorStore — ChromaDB-backed semantic search store.

Import is deferred so chromadb is only required when BRAINDOCK_VECTOR_STORE=true.
Install the optional dependency via:
    pip install 'brain-core[vector]'

ChromaDB docs: https://docs.trychroma.com/
"""

from __future__ import annotations

from typing import List

from .base import VectorItem, VectorResult, VectorStore

_COLLECTION_NAME = "braindock_notes"


class ChromaVectorStore(VectorStore):
    """
    Persistent ChromaDB vector store.

    The collection uses cosine similarity so VectorResult.score is in [0, 1]
    (1 = identical, 0 = orthogonal).  ChromaDB returns distances, so we
    convert: score = 1 − distance.
    """

    def __init__(self, persist_dir: str = ".braindock/chroma") -> None:
        try:
            import chromadb  # noqa: F401  (checked here so error is helpful)
        except ImportError as exc:
            raise RuntimeError(
                "chromadb is not installed.\n"
                "Run: pip install 'brain-core[vector]'\n"
                "or: pip install chromadb"
            ) from exc

        import chromadb as _chroma  # re-import for type access

        self._client = _chroma.PersistentClient(path=persist_dir)
        self._col = self._client.get_or_create_collection(
            name=_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(self, items: List[VectorItem]) -> None:
        if not items:
            return
        self._col.upsert(
            ids=[i.id for i in items],
            documents=[i.text for i in items],
            metadatas=[i.metadata for i in items],
        )

    def query(self, text: str, n_results: int = 5) -> List[VectorResult]:
        count = self._col.count()
        if count == 0:
            return []
        actual_n = min(n_results, count)
        results = self._col.query(query_texts=[text], n_results=actual_n)

        output: List[VectorResult] = []
        for idx, doc_id in enumerate(results["ids"][0]):
            meta = results["metadatas"][0][idx]
            doc = results["documents"][0][idx]
            distance = results["distances"][0][idx]
            score = max(0.0, 1.0 - distance)  # cosine distance → similarity
            output.append(
                VectorResult(
                    id=doc_id,
                    note_path=meta.get("note_path", ""),
                    title=meta.get("title", ""),
                    excerpt=doc[:120],
                    score=round(score, 4),
                )
            )
        return output

    def delete(self, ids: List[str]) -> None:
        if ids:
            self._col.delete(ids=ids)

    def count(self) -> int:
        return self._col.count()
