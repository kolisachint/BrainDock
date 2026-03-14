"""BrainDock vector store package."""

from .base import VectorItem, VectorResult, VectorStore
from .null_store import NullVectorStore


def get_vector_store(enabled: bool = False, persist_dir: str = ".braindock/chroma") -> VectorStore:
    """
    Return the appropriate VectorStore based on the *enabled* flag.

    When *enabled* is False (default), returns a NullVectorStore that
    silently no-ops all calls.  When True, returns a ChromaVectorStore
    (requires: pip install 'brain-core[vector]').
    """
    if not enabled:
        return NullVectorStore()
    from .chroma_store import ChromaVectorStore
    return ChromaVectorStore(persist_dir=persist_dir)


__all__ = [
    "VectorItem",
    "VectorResult",
    "VectorStore",
    "NullVectorStore",
    "get_vector_store",
]
