"""Tests for the idea-to-project promoter."""

import pytest

from brain_core.models import NoteSnapshot
from brain_core.promoter import promote_idea_to_project


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _idea_note(
    path: str = "Brain/Ideas/My Idea.md",
    brain_id: str = "bd_20260314_abc123",
    status: str = "active",
    type_: str = "idea",
) -> NoteSnapshot:
    return NoteSnapshot(
        brain_id=brain_id,
        note_path=path,
        frontmatter={
            "brain_id": brain_id,
            "type": type_,
            "title": "My Idea",
            "status": status,
            "source": "obsidian",
            "sync_state": "unsynced",
        },
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_promote_active_idea_succeeds():
    note = _idea_note(status="active")
    result = promote_idea_to_project(note)
    assert result.success is True
    assert result.brain_id == "bd_20260314_abc123"
    assert result.note_path == "Brain/Ideas/My Idea.md"
    assert result.error is None


def test_promote_pending_idea_succeeds():
    note = _idea_note(status="pending")
    result = promote_idea_to_project(note)
    assert result.success is True


def test_promote_sets_type_to_project():
    note = _idea_note(status="active")
    result = promote_idea_to_project(note)
    assert result.updated_frontmatter["type"] == "project"


def test_promote_sets_status_to_active():
    note = _idea_note(status="pending")
    result = promote_idea_to_project(note)
    assert result.updated_frontmatter["status"] == "active"


def test_promote_sets_updated_at():
    note = _idea_note(status="active")
    result = promote_idea_to_project(note)
    assert "updated_at" in result.updated_frontmatter
    # Should be a UTC ISO string
    assert result.updated_frontmatter["updated_at"].endswith("Z")


def test_promote_preserves_other_fields():
    note = _idea_note(status="active")
    result = promote_idea_to_project(note)
    fm = result.updated_frontmatter
    assert fm["brain_id"] == "bd_20260314_abc123"
    assert fm["source"] == "obsidian"
    assert fm["sync_state"] == "unsynced"


# ---------------------------------------------------------------------------
# Validation failures
# ---------------------------------------------------------------------------


def test_promote_fails_for_non_idea():
    note = _idea_note(type_="research")
    result = promote_idea_to_project(note)
    assert result.success is False
    assert "idea" in result.error.lower()
    assert result.updated_frontmatter == {}


def test_promote_fails_for_project():
    note = _idea_note(type_="project")
    result = promote_idea_to_project(note)
    assert result.success is False


def test_promote_fails_without_brain_id():
    note = NoteSnapshot(
        note_path="Brain/Ideas/No ID.md",
        frontmatter={"type": "idea", "status": "active"},
    )
    result = promote_idea_to_project(note)
    assert result.success is False
    assert "brain_id" in result.error.lower()


def test_promote_fails_for_done_idea():
    note = _idea_note(status="done")
    result = promote_idea_to_project(note)
    assert result.success is False
    assert "done" in result.error


def test_promote_fails_for_stale_idea():
    note = _idea_note(status="stale")
    result = promote_idea_to_project(note)
    assert result.success is False


def test_promote_error_empty_when_success():
    note = _idea_note(status="active")
    result = promote_idea_to_project(note)
    assert result.error is None


def test_promote_updated_frontmatter_empty_on_failure():
    note = _idea_note(type_="task")
    result = promote_idea_to_project(note)
    assert result.updated_frontmatter == {}


# ---------------------------------------------------------------------------
# brain_id from NoteSnapshot field (not frontmatter)
# ---------------------------------------------------------------------------


def test_promote_uses_brain_id_from_snapshot_field():
    """brain_id on the NoteSnapshot itself should be a valid fallback."""
    note = NoteSnapshot(
        brain_id="bd_20260314_fallback",
        note_path="Brain/Ideas/Fallback.md",
        frontmatter={
            # brain_id intentionally omitted from frontmatter
            "type": "idea",
            "status": "active",
        },
    )
    result = promote_idea_to_project(note)
    assert result.success is True
    assert result.brain_id == "bd_20260314_fallback"
