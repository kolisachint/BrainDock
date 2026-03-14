"""
Vector indexer — converts NoteSnapshot objects into VectorItems and manages the index.

build_text_for_indexing  — flatten a note's title, summary, tags, and body excerpt
build_vector_items       — convert a list of snapshots into VectorItems (skips notes without brain_id)
full_reindex             — replace the entire index with the current note set
query_notes              — semantic search wrapper (returns [] for empty / disabled store)
"""

from __future__ import annotations

from typing import List

from ..models import NoteSnapshot
from .base import VectorItem, VectorResult, VectorStore


# ---------------------------------------------------------------------------
# Text preparation
# ---------------------------------------------------------------------------


def build_text_for_indexing(note: NoteSnapshot) -> str:
    """
    Flatten a note's metadata and body excerpt into a single indexable string.

    Order: title → summary → tags → body excerpt (up to 500 chars).
    """
    fm = note.frontmatter
    parts: List[str] = []

    if title := fm.get("title", "").strip():
        parts.append(title)

    if summary := str(fm.get("summary", "")).strip():
        parts.append(summary)

    tags = fm.get("tags", "")
    if isinstance(tags, list):
        parts.extend(t for t in tags if t.strip())
    elif isinstance(tags, str) and tags.strip():
        parts.extend(t.strip() for t in tags.split(",") if t.strip())

    body = _extract_body(note.content)
    if body:
        parts.append(body[:500])

    return " ".join(parts).strip()


def _extract_body(content: str) -> str:
    """Return the note body after the closing --- of the frontmatter block."""
    if not content.startswith("---"):
        return content
    close = content.find("\n---", 3)
    if close == -1:
        return ""
    return content[close + 4:].strip()


# ---------------------------------------------------------------------------
# Index operations
# ---------------------------------------------------------------------------


def build_vector_items(notes: List[NoteSnapshot]) -> List[VectorItem]:
    """Convert snapshots to VectorItems. Notes without brain_id are skipped."""
    items: List[VectorItem] = []
    for note in notes:
        brain_id = note.frontmatter.get("brain_id") or note.brain_id
        if not brain_id:
            continue
        text = build_text_for_indexing(note)
        if not text:
            continue
        fm = note.frontmatter
        metadata: dict = {
            "note_path": note.note_path,
            "type": fm.get("type", ""),
            "title": fm.get("title", ""),
            "tags": str(fm.get("tags", "")),
        }
        items.append(VectorItem(id=brain_id, text=text, metadata=metadata))
    return items


def full_reindex(store: VectorStore, notes: List[NoteSnapshot]) -> int:
    """
    Replace the entire index with the current note set.

    Returns the number of items successfully indexed.
    """
    items = build_vector_items(notes)
    if items:
        store.upsert(items)
    return len(items)


def query_notes(store: VectorStore, text: str, n_results: int = 5) -> List[VectorResult]:
    """
    Semantic search wrapper.

    Returns an empty list if the store is empty or *text* is blank.
    """
    if not text.strip():
        return []
    return store.query(text, n_results=n_results)
