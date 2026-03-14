"""Tests for brain_core.link_analyzer."""

from brain_core.link_analyzer import analyze_missing_links
from brain_core.models import NoteSnapshot


def _note(path: str, title: str, content: str = "", links=None) -> NoteSnapshot:
    return NoteSnapshot(
        note_path=path,
        frontmatter={
            "brain_id": "bd_20260314_test01",
            "type": "idea",
            "title": title,
            "status": "active",
            "source": "obsidian",
            "sync_state": "unsynced",
        },
        content=content,
        links=links or [],
    )


def test_analyze_missing_links_detects_repeated_concepts_and_suggestions():
    notes = [
        _note("Brain/Ideas/A.md", "A", content="[[Topic Hub]] [[Topic Hub]]", links=["Topic Hub"]),
        _note("Brain/Ideas/B.md", "B", content="[[Topic Hub]]", links=["Topic Hub"]),
        _note("Brain/Ideas/C.md", "C", content="[[Brain Dock]]", links=["Brain Dock"]),
        _note("Brain/Ideas/D.md", "BrainDock", content=""),
    ]
    result = analyze_missing_links(notes)
    assert result.unresolved_count >= 2
    assert len(result.repeated_concepts) >= 1
    assert len(result.restructure_suggestions) >= 1


def test_analyze_missing_links_falls_back_to_snapshot_links():
    notes = [
        _note("Brain/Ideas/A.md", "A", content="", links=["Ghost Note"]),
    ]
    result = analyze_missing_links(notes)
    assert result.missing_notes[0].title == "ghost note"
