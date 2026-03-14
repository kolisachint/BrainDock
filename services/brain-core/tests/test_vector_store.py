"""Tests for the vector store abstraction and indexer utilities."""

import pytest

from brain_core.models import NoteSnapshot
from brain_core.vector import NullVectorStore, get_vector_store
from brain_core.vector.base import VectorItem, VectorResult
from brain_core.vector.indexer import (
    build_text_for_indexing,
    build_vector_items,
    full_reindex,
    query_notes,
)


# ---------------------------------------------------------------------------
# NullVectorStore
# ---------------------------------------------------------------------------


def test_null_store_upsert_is_noop():
    store = NullVectorStore()
    store.upsert([VectorItem(id="bd_1", text="hello", metadata={})])
    assert store.count() == 0


def test_null_store_query_returns_empty():
    store = NullVectorStore()
    results = store.query("anything", n_results=5)
    assert results == []


def test_null_store_delete_is_noop():
    store = NullVectorStore()
    store.delete(["bd_1", "bd_2"])  # no error
    assert store.count() == 0


def test_null_store_count_is_zero():
    store = NullVectorStore()
    assert store.count() == 0


# ---------------------------------------------------------------------------
# get_vector_store factory
# ---------------------------------------------------------------------------


def test_get_vector_store_disabled_returns_null():
    store = get_vector_store(enabled=False)
    assert isinstance(store, NullVectorStore)


def test_get_vector_store_enabled_raises_without_chromadb():
    """ChromaDB is not installed in the test env, so this should raise."""
    try:
        import chromadb  # noqa: F401
        pytest.skip("chromadb is installed — skip ImportError test")
    except ImportError:
        pass

    with pytest.raises(RuntimeError, match="chromadb is not installed"):
        get_vector_store(enabled=True)


# ---------------------------------------------------------------------------
# build_text_for_indexing
# ---------------------------------------------------------------------------


def _make_note(
    brain_id="bd_20260314_abc123",
    title="My Note",
    summary="",
    tags="",
    content="",
    note_path="Brain/Ideas/My Note.md",
) -> NoteSnapshot:
    fm: dict = {"brain_id": brain_id, "title": title}
    if summary:
        fm["summary"] = summary
    if tags:
        fm["tags"] = tags
    return NoteSnapshot(
        brain_id=brain_id,
        note_path=note_path,
        frontmatter=fm,
        content=content,
    )


def test_build_text_includes_title():
    note = _make_note(title="Quantum Entanglement Research")
    text = build_text_for_indexing(note)
    assert "Quantum Entanglement Research" in text


def test_build_text_includes_summary():
    note = _make_note(title="Foo", summary="A synthesis of ideas")
    text = build_text_for_indexing(note)
    assert "A synthesis of ideas" in text


def test_build_text_includes_tags_list():
    note = _make_note(title="Foo")
    note.frontmatter["tags"] = ["science", "quantum"]
    text = build_text_for_indexing(note)
    assert "science" in text
    assert "quantum" in text


def test_build_text_includes_tags_string():
    note = _make_note(title="Foo")
    note.frontmatter["tags"] = "science, quantum"
    text = build_text_for_indexing(note)
    assert "science" in text
    assert "quantum" in text


def test_build_text_includes_body_excerpt():
    content = "---\ntitle: Foo\n---\nThis is the body content of the note."
    note = _make_note(title="Foo", content=content)
    text = build_text_for_indexing(note)
    assert "This is the body content" in text


def test_build_text_skips_frontmatter_block():
    content = "---\ntitle: Foo\nbrain_id: bd_1\n---\nBody here."
    note = _make_note(title="Foo", content=content)
    text = build_text_for_indexing(note)
    assert "brain_id" not in text


def test_build_text_empty_note():
    note = NoteSnapshot(note_path="Brain/x.md", frontmatter={}, content="")
    text = build_text_for_indexing(note)
    assert text == ""


# ---------------------------------------------------------------------------
# build_vector_items
# ---------------------------------------------------------------------------


def test_build_vector_items_skips_notes_without_brain_id():
    no_id = NoteSnapshot(note_path="Brain/x.md", frontmatter={"title": "No ID"}, content="body")
    with_id = _make_note(brain_id="bd_20260314_abc", title="With ID", content="body")
    items = build_vector_items([no_id, with_id])
    assert len(items) == 1
    assert items[0].id == "bd_20260314_abc"


def test_build_vector_items_metadata_fields():
    note = _make_note(brain_id="bd_20260314_xyz", title="Test Note", note_path="Brain/Ideas/Test Note.md")
    note.frontmatter["type"] = "idea"
    items = build_vector_items([note])
    assert len(items) == 1
    meta = items[0].metadata
    assert meta["note_path"] == "Brain/Ideas/Test Note.md"
    assert meta["title"] == "Test Note"
    assert meta["type"] == "idea"


def test_build_vector_items_skips_empty_text():
    # Note with brain_id but no title/summary/tags/body → no text → skip
    note = NoteSnapshot(
        brain_id="bd_20260314_empty",
        note_path="Brain/x.md",
        frontmatter={"brain_id": "bd_20260314_empty"},
        content="",
    )
    items = build_vector_items([note])
    assert items == []


# ---------------------------------------------------------------------------
# full_reindex and query_notes (via NullVectorStore)
# ---------------------------------------------------------------------------


def test_full_reindex_returns_count():
    store = NullVectorStore()
    notes = [
        _make_note(brain_id="bd_1", title="Note One"),
        _make_note(brain_id="bd_2", title="Note Two"),
        NoteSnapshot(note_path="Brain/x.md", frontmatter={}, content=""),  # no brain_id → skip
    ]
    count = full_reindex(store, notes)
    assert count == 2  # only two have brain_ids with text


def test_query_notes_empty_text_returns_empty():
    store = NullVectorStore()
    results = query_notes(store, "")
    assert results == []


def test_query_notes_whitespace_returns_empty():
    store = NullVectorStore()
    results = query_notes(store, "   ")
    assert results == []


def test_query_notes_null_store_always_empty():
    store = NullVectorStore()
    results = query_notes(store, "some meaningful query")
    assert results == []
