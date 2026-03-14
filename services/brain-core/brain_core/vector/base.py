"""
Abstract vector store interface.

Keeping the interface thin means the backing store can be swapped:
  NullVectorStore   – always available, no-op (default when flag is off)
  ChromaVectorStore – local persistent ChromaDB (opt-in via BRAINDOCK_VECTOR_STORE=true)
  SqliteVecStore    – TODO: future upgrade path using sqlite-vec

All implementations must be safe to call concurrently from a single thread.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from pydantic import BaseModel


class VectorItem(BaseModel):
    """A note prepared for indexing."""

    id: str                 # brain_id — stable across re-indexes
    text: str               # flattened text: title + summary + tags + body excerpt
    metadata: dict          # note_path, type, title, tags (stored alongside vector)


class VectorResult(BaseModel):
    """A single match returned from a semantic query."""

    id: str                 # brain_id of matching note
    note_path: str
    title: str
    excerpt: str            # first ~120 chars of indexed text
    score: float            # similarity in [0, 1]; higher = more similar


class VectorStore(ABC):
    """Abstract interface for a local vector / semantic search store."""

    @abstractmethod
    def upsert(self, items: List[VectorItem]) -> None:
        """Add or update *items* in the store."""

    @abstractmethod
    def query(self, text: str, n_results: int = 5) -> List[VectorResult]:
        """Return up to *n_results* items most similar to *text*."""

    @abstractmethod
    def delete(self, ids: List[str]) -> None:
        """Remove items with the given *ids* from the store."""

    @abstractmethod
    def count(self) -> int:
        """Return the number of indexed items."""
