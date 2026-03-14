"""Tests for brain_core.review_engine — full heuristic suite."""

import pytest

from brain_core.models import NoteSnapshot, ReminderSnapshot
from brain_core.review_engine import (
    STALE_DAYS,
    _check_idea_promotion_candidates,
    _check_inbox_overflow,
    _check_missing_metadata,
    _check_reminders_no_note,
    _check_research_missing_summary,
    _check_stale_notes,
    _check_tasks_no_due_date,
    run_review,
)


# ---------------------------------------------------------------------------
# Fixtures / factories
# ---------------------------------------------------------------------------


def _note(path: str, **fm_overrides) -> NoteSnapshot:
    """Create a NoteSnapshot with sensible defaults."""
    base = {
        "brain_id": "bd_20260314_test01",
        "type": "idea",
        "title": "Test note",
        "status": "active",
        "source": "obsidian",
        "sync_state": "unsynced",
        "updated_at": "2026-03-14T10:00:00Z",
        "created_at": "2026-03-01T10:00:00Z",
    }
    base.update(fm_overrides)
    return NoteSnapshot(note_path=path, frontmatter=base, content="", links=fm_overrides.get("_links", []))


def _reminder(rid: str, **kwargs) -> ReminderSnapshot:
    return ReminderSnapshot(
        id=rid,
        list_name=kwargs.get("list_name", "Goals"),
        title=kwargs.get("title", "Reminder"),
        note_path=kwargs.get("note_path"),
        brain_id=kwargs.get("brain_id"),
    )


# ---------------------------------------------------------------------------
# Missing metadata
# ---------------------------------------------------------------------------


def test_missing_brain_id_flagged():
    note = NoteSnapshot(
        note_path="Brain/Ideas/x.md",
        frontmatter={"type": "idea", "title": "x", "status": "active",
                     "source": "obsidian", "sync_state": "unsynced"},
        content="", links=[],
    )
    results = _check_missing_metadata([note])
    assert len(results) == 1
    assert "brain_id" in results[0].rationale


def test_complete_metadata_not_flagged():
    note = _note("Brain/Ideas/ok.md")
    results = _check_missing_metadata([note])
    assert results == []


def test_invalid_type_flagged():
    note = NoteSnapshot(
        note_path="Brain/Ideas/bad.md",
        frontmatter={
            "brain_id": "bd_20260314_abc123",
            "type": "unknown_type",
            "title": "x",
            "status": "active",
            "source": "obsidian",
            "sync_state": "unsynced",
        },
        content="", links=[],
    )
    results = _check_missing_metadata([note])
    assert any("valid type" in r.rationale for r in results)


# ---------------------------------------------------------------------------
# Tasks with no due date
# ---------------------------------------------------------------------------


def test_task_no_due_date_flagged():
    note = _note("Brain/Tasks/x.md", type="task")
    results = _check_tasks_no_due_date([note])
    assert len(results) == 1


def test_task_with_due_date_ok():
    note = _note("Brain/Tasks/x.md", type="task", due_at="2026-03-20")
    results = _check_tasks_no_due_date([note])
    assert results == []


def test_non_task_not_flagged():
    note = _note("Brain/Ideas/x.md", type="idea")
    results = _check_tasks_no_due_date([note])
    assert results == []


# ---------------------------------------------------------------------------
# Reminders with no linked note
# ---------------------------------------------------------------------------


def test_reminder_no_note_flagged():
    r = _reminder("r_001")
    results = _check_reminders_no_note([r])
    assert len(results) == 1


def test_reminder_with_note_path_ok():
    r = _reminder("r_001", note_path="Brain/Tasks/x.md")
    results = _check_reminders_no_note([r])
    assert results == []


def test_reminder_with_brain_id_ok():
    r = _reminder("r_001", brain_id="bd_20260314_abc123")
    results = _check_reminders_no_note([r])
    assert results == []


# ---------------------------------------------------------------------------
# Inbox overflow
# ---------------------------------------------------------------------------


def test_inbox_overflow_threshold():
    # Exactly at threshold — no flag
    notes = [_note(f"Brain/Inbox/item{i}.md") for i in range(3)]
    assert _check_inbox_overflow(notes) == []

    # One over threshold — flag
    notes.append(_note("Brain/Inbox/extra.md"))
    results = _check_inbox_overflow(notes)
    assert len(results) == 1
    assert "4" in results[0].rationale


def test_non_inbox_notes_ignored():
    notes = [_note(f"Brain/Ideas/item{i}.md") for i in range(10)]
    assert _check_inbox_overflow(notes) == []


# ---------------------------------------------------------------------------
# Idea promotion candidates
# ---------------------------------------------------------------------------


def test_idea_with_enough_links_flagged():
    note = NoteSnapshot(
        note_path="Brain/Ideas/big.md",
        frontmatter={"brain_id": "bd_20260314_x", "type": "idea",
                     "title": "Big Idea", "status": "active",
                     "source": "obsidian", "sync_state": "unsynced",
                     "updated_at": "2026-03-14T10:00:00Z"},
        content="", links=["Projects/A", "Research/B"],
    )
    results = _check_idea_promotion_candidates([note])
    assert len(results) == 1
    assert "promote" in results[0].suggestion_type


def test_idea_with_few_links_ok():
    note = NoteSnapshot(
        note_path="Brain/Ideas/small.md",
        frontmatter={"brain_id": "bd_20260314_x", "type": "idea",
                     "title": "Small", "status": "active",
                     "source": "obsidian", "sync_state": "unsynced",
                     "updated_at": "2026-03-14T10:00:00Z"},
        content="", links=["Projects/A"],
    )
    assert _check_idea_promotion_candidates([note]) == []


def test_done_idea_not_flagged():
    note = NoteSnapshot(
        note_path="Brain/Ideas/done.md",
        frontmatter={"brain_id": "bd_20260314_x", "type": "idea",
                     "title": "Done", "status": "done",
                     "source": "obsidian", "sync_state": "unsynced",
                     "updated_at": "2026-03-14T10:00:00Z"},
        content="", links=["A", "B", "C"],
    )
    assert _check_idea_promotion_candidates([note]) == []


# ---------------------------------------------------------------------------
# Research missing summary
# ---------------------------------------------------------------------------


def test_research_no_summary_flagged():
    note = _note("Brain/Research/x.md", type="research")
    results = _check_research_missing_summary([note])
    assert len(results) == 1


def test_research_with_real_summary_ok():
    note = _note("Brain/Research/x.md", type="research",
                 summary="Two-way sync between Obsidian and Reminders using shared IDs.")
    results = _check_research_missing_summary([note])
    assert results == []


def test_research_with_placeholder_summary_flagged():
    note = _note("Brain/Research/x.md", type="research",
                 summary="_One-paragraph synthesis of this research topic._")
    results = _check_research_missing_summary([note])
    assert len(results) == 1


# ---------------------------------------------------------------------------
# Stale notes
# ---------------------------------------------------------------------------


def test_stale_note_flagged():
    # Set updated_at to well over STALE_DAYS ago
    note = _note("Brain/Ideas/old.md", updated_at="2025-01-01T10:00:00Z")
    results = _check_stale_notes([note])
    assert len(results) == 1


def test_fresh_note_not_flagged():
    note = _note("Brain/Ideas/fresh.md", updated_at="2026-03-14T10:00:00Z")
    # Only flag if clearly stale; a note with today's date should not be flagged
    results = _check_stale_notes([note])
    assert results == []


def test_review_and_dashboard_not_checked():
    review = _note("Brain/Reviews/2026-03-14.md", type="review",
                   updated_at="2025-01-01T10:00:00Z")
    dashboard = _note("Brain/Dashboards/Goals.md", type="dashboard",
                      updated_at="2025-01-01T10:00:00Z")
    assert _check_stale_notes([review, dashboard]) == []


# ---------------------------------------------------------------------------
# Integration: run_review output
# ---------------------------------------------------------------------------


def test_run_review_returns_review_note():
    notes = [_note("Brain/Ideas/a.md"), _note("Brain/Tasks/b.md", type="task")]
    result = run_review(notes=notes, reminders=[])
    assert "Brain Review" in result.title
    assert "# Brain Review" in result.content
    assert isinstance(result.suggestions, list)


def test_run_review_sections_present():
    result = run_review(notes=[], reminders=[])
    assert "## Missing metadata" in result.content
    assert "## Open loops" in result.content
    assert "## Restructure candidates" in result.content
    assert "## Stale notes" in result.content
    assert "## Suggested next actions" in result.content


def test_run_review_healthy_brain():
    # A clean note with no issues should report healthy
    result = run_review(notes=[], reminders=[])
    assert "Brain looks healthy" in result.content
