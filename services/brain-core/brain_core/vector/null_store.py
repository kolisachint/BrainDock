"""NullVectorStore — a no-op implementation used when vector search is disabled."""

from __future__ import annotations

from typing import List

from .base import VectorItem, VectorResult, VectorStore


class NullVectorStore(VectorStore):
    """
    No-op vector store.

    Upserts and deletes are silently ignored; queries always return [].
    Used as the default when BRAINDOCK_VECTOR_STORE is not set or is false.
    """

    def upsert(self, items: List[VectorItem]) -> None:
        pass

    def query(self, text: str, n_results: int = 5) -> List[VectorResult]:
        return []

    def delete(self, ids: List[str]) -> None:
        pass

    def count(self) -> int:
        return 0
