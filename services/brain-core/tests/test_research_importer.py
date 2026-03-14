"""Tests for brain_core.research_importer."""

from brain_core.models import NoteSnapshot
from brain_core.research_importer import import_research_markdown


def _note(path: str, title: str) -> NoteSnapshot:
    return NoteSnapshot(
        note_path=path,
        frontmatter={
            "brain_id": "bd_20260314_test01",
            "type": "project",
            "title": title,
            "status": "active",
            "source": "obsidian",
            "sync_state": "unsynced",
        },
        content="",
        links=[],
    )


def test_import_research_markdown_normalizes_frontmatter_and_summary():
    raw = "# Research Export\n\nInteresting findings."
    result = import_research_markdown(raw, [])
    assert result.note_path.endswith("Brain/Research/Research Export.md")
    assert "type: research" in result.normalized_content
    assert "## Summary" in result.normalized_content
    assert result.title == "Research Export"


def test_import_research_markdown_preserves_source_metadata():
    raw = "---\ntitle: Existing Title\nsource_url: https://example.com\n---\n\nBody"
    result = import_research_markdown(raw, [], source_label="Perplexity export")
    assert "source: Perplexity export" in result.normalized_content
    assert "source_url: https://example.com" in result.normalized_content


def test_import_research_markdown_suggests_related_notes():
    notes = [
        _note("Brain/Projects/BrainDock.md", "BrainDock"),
        _note("Brain/Ideas/Obsidian workflow.md", "Obsidian workflow"),
    ]
    raw = "# BrainDock research\n\nThis markdown export covers an Obsidian workflow."
    result = import_research_markdown(raw, notes)
    assert len(result.suggested_links) >= 1
    assert "## Related BrainDock Notes" in result.normalized_content
